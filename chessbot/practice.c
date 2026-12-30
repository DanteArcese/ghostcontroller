// Practice: the bot plays itself, then learns from those games. practice.py runs this.
//
//   practice play  BRAIN NET OUT SECONDS THREADS NODES SEED STARTS     (NET is - for none)
//   practice learn OUT EPOCHS SHARE THREADS SEED FILE...
//
// STARTS has the moves of the bot's real games, one game a line. Half of the practice games start a few moves
// into one of those, so that it practices what it really meets. The other half start with random moves.
// It starts from the brain the bot built from its real games, and every position comes from its own play.

#include "think.c"

#include <pthread.h>

typedef struct { // one position, in 32 bytes
  U64 all;
  uint8_t kinds[16]; // half a byte for each piece, in square order: kind + 8 for black
  int16_t score; // what the bot thought, for the side to move, in thousandths
  uint8_t turn, result; // result for the side to move: 0 lost, 1 drew, 2 won
  uint8_t spare[4];
} Sample;

static U64 next_random(U64 *s) {
  *s ^= *s >> 12, *s ^= *s << 25, *s ^= *s >> 27;
  return *s * 2685821657736338717ULL;
}

static Sample pack(const Board *b, int score) {
  Sample s = {.all = b->side[0] | b->side[1], .score = score > 32000 ? 32000 : score < -32000 ? -32000 : score, .turn = b->turn};
  int i = 0;
  for (U64 p = s.all; p; p &= p - 1, i++) {
    int q = FIRST(p);
    s.kinds[i / 2] |= (b->at[q] | (b->side[BLACK] & BIT(q) ? 8 : 0)) << (i % 2 * 4);
  }
  return s;
}

// ---- Playing --------------------------------------------------------------------------------

typedef struct {
  float weights[390];
  int16_t *net;
  int32_t base[STAGES];
  int nodes;
  double seconds;
  U64 seed;
  FILE *out;
  pthread_mutex_t *lock;
  char **starts;
  int start_count;
  long long games, kept, decided;
} Player;

static void *play_games(void *arg) {
  Player *p = arg;
  Engine *e = engine_new(8);
  engine_learn(e, p->weights);
  if (p->net) engine_net(e, p->net, p->base);
  double end = seconds_now() + p->seconds;
  Sample game[600];
  while (seconds_now() < end) {
    Board b, next;
    read_fen(e, &b, "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1");
    e->now = 0, e->past[e->now++] = b.key;
    memset(e->memory, 0, (e->mask + 1) * sizeof(Memory));
    memset(e->history, 0, sizeof e->history);
    int random = 6 + next_random(&p->seed) % 5, n = 0, winner = -1;
    if (p->start_count && next_random(&p->seed) % 2) {
      const char *line = p->starts[next_random(&p->seed) % p->start_count];
      int follow = 2 + next_random(&p->seed) % 20;
      for (Move m; follow-- && (m = read_move(e, &b, &line));) {
        play(e, &b, &next, m);
        b = next;
        e->past[e->now++] = b.key;
      }
      random = 1 + next_random(&p->seed) % 2;
    }
    for (int ply = 0; ply < 500; ply++) {
      Move moves[MAX_MOVES], m;
      int count = legal_moves(e, &b, moves), check = in_check(&b), score = 0, depth;
      if (!count) {
        if (check) winner = !b.turn;
        break;
      }
      if (b.clock >= 100 || is_draw(e, &b)) break;
      if (ply < random) {
        m = moves[next_random(&p->seed) % count];
      } else {
        e->limit = p->nodes;
        e->stop = 0;
        m = think(e, &b, moves, count, 1e9, 1, 60, &score, &depth);
        if (ply == random && abs(score) > 2500) { // a lopsided start teaches little
          n = -1;
          break;
        }
        if (abs(score) > WON) {
          winner = score > 0 ? b.turn : !b.turn;
          break;
        }
        // Positions in the middle of a fight are settled by looking ahead, not by judging.
        if (!check && is_quiet(&b, m)) game[n++] = pack(&b, score);
      }
      play(e, &b, &next, m);
      b = next;
      e->past[e->now++] = b.key;
    }
    if (n <= 0) continue;
    for (int i = 0; i < n; i++) game[i].result = winner < 0 ? 1 : winner == game[i].turn ? 2 : 0;
    pthread_mutex_lock(p->lock);
    fwrite(game, sizeof *game, n, p->out);
    pthread_mutex_unlock(p->lock);
    p->games++, p->kept += n, p->decided += winner >= 0;
  }
  engine_free(e);
  return NULL;
}

// ---- Learning -------------------------------------------------------------------------------

#define WHOLE ((INPUTS + 1 + 2 * STAGES) * CELLS) // the numbers kept in 16 bits
#define NUMBERS (WHOLE + STAGES)
#define BATCH 16384

typedef struct {
  const Sample *data;
  const uint32_t *order;
  int from, to;
  const float *w;
  float *grad, share;
  double loss;
} Student;

static void *study(void *arg) {
  Student *t = arg;
  memset(t->grad, 0, NUMBERS * sizeof(float));
  const float *bias = t->w + INPUTS * CELLS, *out = bias + CELLS;
  float *g_bias = t->grad + INPUTS * CELLS, *g_out = g_bias + CELLS;
  t->loss = 0;
  for (int i = t->from; i < t->to; i++) {
    const Sample *s = &t->data[t->order[i]];
    int inputs[2][32], n = 0;
    for (U64 p = s->all; p && n < 32; p &= p - 1, n++) {
      int q = FIRST(p), k = s->kinds[n / 2] >> (n % 2 * 4) & 15;
      for (int v = 0; v < 2; v++) inputs[v][n] = input_for(v ? !s->turn : s->turn, k >> 3, k & 7, q) * CELLS;
    }
    int stage = (n - 1) / 4;
    const float *weigh = out + stage * 2 * CELLS;
    float *g_weigh = g_out + stage * 2 * CELLS, cells[2][CELLS], value = t->w[WHOLE + stage];
    for (int v = 0; v < 2; v++) {
      memcpy(cells[v], bias, sizeof cells[v]);
      for (int j = 0; j < n; j++)
        for (int c = 0; c < CELLS; c++) cells[v][c] += t->w[inputs[v][j] + c];
      float part = 0;
      for (int c = 0; c < CELLS; c++) {
        float on = cells[v][c] < 0 ? 0 : cells[v][c] > 1 ? 1 : cells[v][c];
        cells[v][c] = on;
        part += on * on * weigh[v * CELLS + c];
      }
      value += part;
    }
    float guess = 1 / (1 + expf(-STRETCH * value)), thought = 1 / (1 + expf(-s->score / (float)UNIT));
    float goal = t->share * s->result / 2 + (1 - t->share) * thought, miss = guess - goal;
    t->loss += miss * miss;
    miss *= STRETCH;
    t->grad[WHOLE + stage] += miss;
    for (int v = 0; v < 2; v++) {
      float back[CELLS];
      for (int c = 0; c < CELLS; c++) {
        float on = cells[v][c];
        g_weigh[v * CELLS + c] += miss * on * on;
        back[c] = on > 0 && on < 1 ? miss * 2 * on * weigh[v * CELLS + c] : 0;
        g_bias[c] += back[c];
      }
      for (int j = 0; j < n; j++)
        for (int c = 0; c < CELLS; c++) t->grad[inputs[v][j] + c] += back[c];
    }
  }
  return NULL;
}

static float *start_blank(U64 seed) { // tiny random numbers, so the cells can grow apart. It knows nothing
  float *w = calloc(NUMBERS, sizeof(float));
  for (int i = 0; i < (INPUTS + 1) * CELLS; i++) w[i] = ((next_random(&seed) >> 40) / 16777216.0f - 0.5f) * 0.1f;
  for (int i = 0; i < 2 * CELLS; i++) { // the same for every stage
    float x = ((next_random(&seed) >> 40) / 16777216.0f - 0.5f) * 0.1f;
    for (int s = 0; s < STAGES; s++) w[(INPUTS + 1 + 2 * s) * CELLS + i] = x;
  }
  return w;
}

static int learn(int argc, char **argv) {
  const char *out = argv[2];
  int epochs = atoi(argv[3]), threads = atoi(argv[5]);
  float share = atof(argv[4]);
  U64 seed = atoll(argv[6]) * 7919 + 1;
  long long total = 0;
  Sample *data = NULL;
  for (int i = 7; i < argc; i++) {
    FILE *f = fopen(argv[i], "rb");
    if (!f) return perror(argv[i]), 1;
    fseek(f, 0, SEEK_END);
    long long n = ftell(f) / sizeof(Sample);
    rewind(f);
    data = realloc(data, (total + n) * sizeof(Sample));
    total += fread(data + total, sizeof(Sample), n, f);
    fclose(f);
  }
  uint32_t *order = malloc(total * sizeof *order);
  for (long long i = 0; i < total; i++) order[i] = i;
  float *w = start_blank(seed), *m = calloc(NUMBERS, 4), *v = calloc(NUMBERS, 4), *grads = malloc(NUMBERS * 4L * threads);
  long long held = total / 50, steps = (total - held) / BATCH * epochs, step = 0; // 2% is kept aside to check on
  for (long long i = total - 1; i > 0; i--) {
    long long j = next_random(&seed) % (i + 1);
    uint32_t t = order[i];
    order[i] = order[j], order[j] = t;
  }
  Student crew[64];
  pthread_t ids[64];
  for (int epoch = 0; epoch <= epochs; epoch++) {
    long long n = total - held;
    double loss = 0;
    int checking = epoch == epochs;
    for (long long i = n - 1; i > 0 && !checking; i--) {
      long long j = next_random(&seed) % (i + 1);
      uint32_t t = order[i];
      order[i] = order[j], order[j] = t;
    }
    long long batches = checking ? 1 : n / BATCH;
    for (long long k = 0; k < batches; k++) {
      long long from = checking ? n : k * BATCH, size = checking ? held : BATCH;
      for (int t = 0; t < threads; t++) {
        crew[t] = (Student){data, order, from + size * t / threads, from + size * (t + 1) / threads, w, grads + (long)NUMBERS * t, share, 0};
        pthread_create(&ids[t], NULL, study, &crew[t]);
      }
      for (int t = 0; t < threads; t++) pthread_join(ids[t], NULL), loss += crew[t].loss;
      if (checking) break;
      step++;
      float rate = 0.001f * (0.02f + 0.98f * 0.5f * (1 + cosf(3.14159265f * step / steps)));
      float fix_m = 1 / (1 - powf(0.9f, step)), fix_v = 1 / (1 - powf(0.999f, step));
      for (int i = 0; i < NUMBERS; i++) {
        float g = 0;
        for (int t = 0; t < threads; t++) g += grads[(long)NUMBERS * t + i];
        g /= BATCH;
        m[i] = 0.9f * m[i] + 0.1f * g;
        v[i] = 0.999f * v[i] + 0.001f * g * g;
        w[i] -= rate * m[i] * fix_m / (sqrtf(v[i] * fix_v) + 1e-8f);
        float most = i >= (INPUTS + 1) * CELLS ? 1.98f : 3.0f;
        if (i < WHOLE) w[i] = w[i] > most ? most : w[i] < -most ? -most : w[i];
      }
    }
    printf("%s %d: %.5f\n", checking ? "kept aside" : "round", epoch + 1, sqrt(loss / (checking ? held : batches * BATCH)));
    fflush(stdout);
  }
  FILE *f = fopen(out, "wb");
  if (!f) return perror(out), 1;
  for (int i = 0; i < WHOLE; i++) {
    int16_t x = lrintf(w[i] * (i >= (INPUTS + 1) * CELLS ? FINE : FULL));
    fwrite(&x, 2, 1, f);
  }
  for (int s = 0; s < STAGES; s++) {
    int32_t base = lrintf(w[WHOLE + s] * FULL * FINE);
    fwrite(&base, 4, 1, f);
  }
  return fclose(f);
}

int main(int argc, char **argv) {
  if (argc > 7 && !strcmp(argv[1], "learn")) return learn(argc, argv);
  if (argc != 10 || strcmp(argv[1], "play")) return fprintf(stderr, "see the top of practice.c\n"), 1;
  prepare();
  Player p = {.seconds = atof(argv[5]), .nodes = atoi(argv[7])}, crew[64];
  FILE *f = fopen(argv[2], "rb");
  if (!f || fread(p.weights, 4, 390, f) != 390) return fprintf(stderr, "can't read %s\n", argv[2]), 1;
  fclose(f);
  if (strcmp(argv[3], "-")) {
    p.net = malloc(WHOLE * 2);
    f = fopen(argv[3], "rb");
    if (!f || fread(p.net, 2, WHOLE, f) != WHOLE || fread(p.base, 4, STAGES, f) != STAGES) return fprintf(stderr, "can't read %s\n", argv[3]), 1;
    fclose(f);
  }
  if (!(f = fopen(argv[9], "r"))) return perror(argv[9]), 1;
  char *line = NULL;
  size_t room = 0;
  while (getline(&line, &room, f) > 0) {
    p.starts = realloc(p.starts, (p.start_count + 1) * sizeof *p.starts);
    p.starts[p.start_count++] = strdup(line);
  }
  fclose(f);
  pthread_mutex_t lock = PTHREAD_MUTEX_INITIALIZER;
  pthread_t ids[64];
  int threads = atoi(argv[6]);
  p.lock = &lock;
  if (!(p.out = fopen(argv[4], "wb"))) return perror(argv[4]), 1;
  for (int t = 0; t < threads; t++) {
    crew[t] = p, crew[t].seed = (atoll(argv[8]) * 1000 + t + 1) * 0x9E3779B97F4A7C15ULL;
    pthread_create(&ids[t], NULL, play_games, &crew[t]);
  }
  long long games = 0, kept = 0, decided = 0;
  for (int t = 0; t < threads; t++) pthread_join(ids[t], NULL), games += crew[t].games, kept += crew[t].kept, decided += crew[t].decided;
  printf("%lld games, %lld with a winner, %lld positions\n", games, decided, kept);
  return fclose(p.out);
}
