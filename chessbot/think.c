// How the bot thinks: try moves, try the replies, and keep the line that ends best.
//
// This took over from search.py in version 2, in C so that it sees far more positions in the same
// time. Like version 1 it knows the rules and nothing else. Every value comes from the brain or the
// net, which are learned from the bot's own games. None of how it searches is chess advice: it
// follows captures to the end before judging a position, and it spends less time on moves that look
// unlikely to matter. Several threads can search at once, sharing what they find in one memory.
//
// setup.sh and start.sh compile this file. thinker.py calls it.

#include <math.h>
#include <pthread.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

typedef uint64_t U64;
typedef uint16_t Move; // from | to << 6 | promotion piece << 12

enum { PAWN, KNIGHT, BISHOP, ROOK, QUEEN, KING, NONE };
enum { WHITE, BLACK };
enum { EXACT = 1, AT_LEAST, AT_MOST };

#define UNIT 1000 // the brain's 1.0
#ifndef CELLS
#define CELLS 256 // in the brain's hidden layer, for each side
#endif
#define STAGES 8 // the cells are weighed differently as pieces come off the board
#define INPUTS 768 // mine or theirs, 6 kinds of piece, 64 squares
#define FULL 255 // a cell that is fully on
#define FINE 64 // steps in the outgoing weights
#define STRETCH 4 // what the outgoing weights are multiplied by, so that they can stay small
#define MATE 1000000
#define WON (MATE - 1000) // scores past this are a forced mate
#define INF (MATE * 2)
#define MAX_PLY 128
#define MAX_MOVES 256
#define MAX_GAME 2048
#define MAX_THREADS 32

// For what several threads share
#define READ(x) __atomic_load_n(&(x), __ATOMIC_RELAXED)
#define WRITE(x, y) __atomic_store_n(&(x), (y), __ATOMIC_RELAXED)

#define BIT(s) (1ULL << (s))
#define FIRST(b) __builtin_ctzll(b)
#define COUNT(b) __builtin_popcountll(b)
#define FROM(m) ((m) & 63)
#define TO(m) (((m) >> 6) & 63)
#define PROMO(m) ((m) >> 12) // 0 when it isn't a promotion
#define MOVE(f, t, p) ((Move)((f) | (t) << 6 | (p) << 12))

typedef struct {
  U64 piece[2][6], side[2], key;
  uint8_t at[64]; // piece type on each square
  int turn, castle, ep, clock; // ep is -1 when there is none
  int value; // the piece-and-square score for white, kept up to date move by move
  int16_t cells[2][CELLS]; // the hidden layer as each side sees the board. Only used with a net
} Board;

// The net: which cells each piece on each square switches on, and what each cell is worth to the side to move.
typedef struct {
  int16_t in[INPUTS][CELLS], bias[CELLS], out[STAGES][2 * CELLS];
  int32_t base[STAGES];
} Net;

typedef struct {
  int n, sign[4], input[4][2];
} Changes;

typedef struct {
  int32_t score;
  Move move;
  int8_t depth;
  uint8_t kind;
} Fact;

// One remembered position. Several threads read and write these without waiting for each other, so the
// lock is the key mixed with the fact: a pair that was half overwritten doesn't match and is ignored.
typedef struct {
  U64 lock, fact;
} Memory;

typedef struct Engine {
  int table[2][6][64]; // what a piece on a square adds to white's chances
  int worth[7]; // average worth of each piece, for ordering captures
  int margin;
  Memory *memory;
  U64 mask;
  U64 past[MAX_GAME + MAX_PLY];
  int now; // how many positions are in `past`
  Move killers[MAX_PLY][2];
  int history[2][64][64];
  double end;
  long long nodes, limit; // positions looked at, and how many are allowed (0 for any)
  int stop; // the helpers read their boss's
  Net *net; // NULL for version 2's brain
  int evals[MAX_PLY]; // what the brain made of each position on the way here
  struct Engine *helpers[MAX_THREADS]; // they look at the same position and share the memory
  int helping; // how many there are
  struct Engine *boss; // for a helper: it stops when its boss does
} Engine;

// ---- The rules: how pieces move -------------------------------------------------------------

static U64 KNIGHT_TO[64], KING_TO[64], PAWN_HITS[2][64], RAY[8][64];
static U64 KEY_PIECE[2][6][64], KEY_CASTLE[16], KEY_EP[64], KEY_TURN;
static int KEEPS[64]; // castling rights left after a move from or to this square
static int REDUCE[64][64];
static const int STEP[8][2] = {{0, 1}, {1, 0}, {1, 1}, {-1, 1}, {0, -1}, {-1, 0}, {-1, -1}, {1, -1}}; // the first four go up the board
static int READY;

static U64 random64(void) {
  static U64 s = 0x9E3779B97F4A7C15ULL;
  s ^= s >> 12, s ^= s << 25, s ^= s >> 27;
  return s * 2685821657736338717ULL;
}

static U64 step(int s, int dx, int dy) {
  int x = (s & 7) + dx, y = (s >> 3) + dy;
  return x < 0 || x > 7 || y < 0 || y > 7 ? 0 : BIT(y * 8 + x);
}

static void prepare(void) {
  if (READY) return;
  for (int s = 0; s < 64; s++) {
    for (int dx = -2; dx <= 2; dx++)
      for (int dy = -2; dy <= 2; dy++) {
        if (dx * dx + dy * dy == 5) KNIGHT_TO[s] |= step(s, dx, dy);
        if ((dx || dy) && abs(dx) < 2 && abs(dy) < 2) KING_TO[s] |= step(s, dx, dy);
      }
    PAWN_HITS[WHITE][s] = step(s, -1, 1) | step(s, 1, 1);
    PAWN_HITS[BLACK][s] = step(s, -1, -1) | step(s, 1, -1);
    // STEP is in this order: north, east, north-east, north-west, then their opposites
    for (int d = 0; d < 8; d++)
      for (int n = 1; n < 8; n++) RAY[d][s] |= step(s, STEP[d][0] * n, STEP[d][1] * n);
    KEEPS[s] = 15;
    KEY_EP[s] = random64();
    for (int c = 0; c < 2; c++)
      for (int k = 0; k < 6; k++) KEY_PIECE[c][k][s] = random64();
  }
  KEEPS[4] = 12, KEEPS[7] = 14, KEEPS[0] = 13, KEEPS[60] = 3, KEEPS[63] = 11, KEEPS[56] = 7;
  for (int i = 0; i < 16; i++) KEY_CASTLE[i] = random64();
  KEY_TURN = random64();
  for (int d = 1; d < 64; d++)
    for (int n = 1; n < 64; n++) REDUCE[d][n] = (int)(0.5 + log(d) * log(n) / 2);
  READY = 1;
}

static inline U64 slide(int d, int s, U64 all) {
  U64 ray = RAY[d][s], hit = ray & all;
  if (hit) ray ^= RAY[d][d < 4 ? FIRST(hit) : 63 - __builtin_clzll(hit)];
  return ray;
}
static inline U64 straight(int s, U64 all) { return slide(0, s, all) | slide(1, s, all) | slide(4, s, all) | slide(5, s, all); }
static inline U64 diagonal(int s, U64 all) { return slide(2, s, all) | slide(3, s, all) | slide(6, s, all) | slide(7, s, all); }

static U64 reach(int kind, int s, U64 all) {
  switch (kind) {
    case KNIGHT: return KNIGHT_TO[s];
    case BISHOP: return diagonal(s, all);
    case ROOK: return straight(s, all);
    case QUEEN: return straight(s, all) | diagonal(s, all);
    default: return KING_TO[s];
  }
}

static int attacked(const Board *b, int s, int by) {
  const U64 *p = b->piece[by], all = b->side[0] | b->side[1];
  if (PAWN_HITS[!by][s] & p[PAWN] || KNIGHT_TO[s] & p[KNIGHT] || KING_TO[s] & p[KING]) return 1;
  if (diagonal(s, all) & (p[BISHOP] | p[QUEEN])) return 1;
  return (straight(s, all) & (p[ROOK] | p[QUEEN])) != 0;
}

static inline int in_check(const Board *b) { return attacked(b, FIRST(b->piece[b->turn][KING]), !b->turn); }

static Move *add_pawn(Move *m, int from, int to) {
  if (to < 8 || to > 55) {
    for (int k = QUEEN; k >= KNIGHT; k--) *m++ = MOVE(from, to, k);
  } else {
    *m++ = MOVE(from, to, 0);
  }
  return m;
}

// Every move, including ones that leave the king in check: `play` turns those down.
static int list_moves(const Board *b, Move *start, int captures_only) {
  Move *m = start;
  int us = b->turn, up = us == WHITE ? 8 : -8;
  U64 theirs = b->side[!us], all = theirs | b->side[us], goal = captures_only ? theirs : ~b->side[us];
  for (U64 p = b->piece[us][PAWN]; p; p &= p - 1) {
    int s = FIRST(p), t = s + up, last = t < 8 || t > 55;
    U64 hits = PAWN_HITS[us][s] & (theirs | (b->ep >= 0 ? BIT(b->ep) : 0));
    for (; hits; hits &= hits - 1) m = add_pawn(m, s, FIRST(hits));
    if (!(all & BIT(t)) && (!captures_only || last)) {
      m = add_pawn(m, s, t);
      if (!last && (s >> 3) == (us == WHITE ? 1 : 6) && !(all & BIT(t + up))) *m++ = MOVE(s, t + up, 0);
    }
  }
  for (int k = KNIGHT; k <= KING; k++)
    for (U64 p = b->piece[us][k]; p; p &= p - 1) {
      int s = FIRST(p);
      for (U64 to = reach(k, s, all) & goal; to; to &= to - 1) *m++ = MOVE(s, FIRST(to), 0);
    }
  if (!captures_only) {
    int home = us == WHITE ? 4 : 60, rights = us == WHITE ? b->castle : b->castle >> 2;
    if (rights & 1 && !(all & (BIT(home + 1) | BIT(home + 2))) && !attacked(b, home, !us) && !attacked(b, home + 1, !us)) *m++ = MOVE(home, home + 2, 0);
    if (rights & 2 && !(all & (BIT(home - 1) | BIT(home - 2) | BIT(home - 3))) && !attacked(b, home, !us) && !attacked(b, home - 1, !us)) *m++ = MOVE(home, home - 2, 0);
  }
  return (int)(m - start);
}

static inline int input_for(int viewer, int color, int kind, int s) { return (color != viewer) * 384 + kind * 64 + (viewer == WHITE ? s : s ^ 56); }

static inline void toggle(const Engine *e, Board *b, Changes *ch, int color, int kind, int s, int sign) {
  if (ch) {
    ch->sign[ch->n] = sign;
    ch->input[ch->n][0] = input_for(WHITE, color, kind, s);
    ch->input[ch->n++][1] = input_for(BLACK, color, kind, s);
  }
  b->piece[color][kind] ^= BIT(s);
  b->side[color] ^= BIT(s);
  b->key ^= KEY_PIECE[color][kind][s];
  b->value += sign * e->table[color][kind][s];
}

static void update_cells(const Net *net, Board *b, const Changes *ch) {
  for (int v = 0; v < 2; v++)
    for (int i = 0; i < ch->n; i++) {
      int16_t *cells = b->cells[v];
      const int16_t *in = net->in[ch->input[i][v]];
      if (ch->sign[i] > 0) for (int c = 0; c < CELLS; c++) cells[c] += in[c];
      else for (int c = 0; c < CELLS; c++) cells[c] -= in[c];
    }
}

static void fill_cells(const Net *net, Board *b) {
  for (int v = 0; v < 2; v++) {
    memcpy(b->cells[v], net->bias, sizeof net->bias);
    for (int color = 0; color < 2; color++)
      for (int k = 0; k < 6; k++)
        for (U64 p = b->piece[color][k]; p; p &= p - 1) {
          const int16_t *in = net->in[input_for(v, color, k, FIRST(p))];
          for (int c = 0; c < CELLS; c++) b->cells[v][c] += in[c];
        }
  }
}

// What the brain makes of a position for the side to move, without looking ahead.
static int judge(const Engine *e, const Board *b) {
  int value = b->turn == WHITE ? b->value : -b->value;
  if (!e->net) return value;
  int stage = (COUNT(b->side[0] | b->side[1]) - 1) / 4;
  int64_t sum = 0;
  for (int v = 0; v < 2; v++) {
    const int16_t *cells = b->cells[v ? !b->turn : b->turn], *out = e->net->out[stage] + v * CELLS;
    for (int half = 0; half < CELLS; half += 128) { // in parts that can't overflow
      int32_t part = 0;
      for (int c = half; c < half + 128; c++) {
        int16_t on = cells[c] < 0 ? 0 : cells[c] > FULL ? FULL : cells[c];
        part += (int16_t)(on * out[c]) * on; // on * out fits: 255 * 127 < 32768
      }
      sum += part;
    }
  }
  return value + (int)((sum / FULL + e->net->base[stage]) * (UNIT * STRETCH) / (FULL * FINE));
}

static inline int is_en_passant(const Board *b, Move m) { return b->at[FROM(m)] == PAWN && TO(m) == b->ep; }
static inline int is_quiet(const Board *b, Move m) { return b->at[TO(m)] == NONE && !PROMO(m) && !is_en_passant(b, m); }

// Plays a move on a copy of the board. Returns 0 if it would leave the king in check.
static int play(const Engine *e, const Board *b, Board *n, Move m) {
  int us = b->turn, from = FROM(m), to = TO(m), kind = b->at[from], taken = b->at[to];
  Changes changes = {0}, *ch = &changes;
  *n = *b;
  n->clock++;
  if (b->ep >= 0) n->key ^= KEY_EP[b->ep];
  n->ep = -1;
  if (taken != NONE) {
    toggle(e, n, ch, !us, taken, to, -1);
    n->clock = 0;
  }
  toggle(e, n, ch, us, kind, from, -1);
  n->at[from] = NONE;
  int becomes = PROMO(m) ? PROMO(m) : kind;
  toggle(e, n, ch, us, becomes, to, 1);
  n->at[to] = becomes;
  if (kind == PAWN) {
    n->clock = 0;
    if (to == b->ep) {
      int s = us == WHITE ? to - 8 : to + 8;
      toggle(e, n, ch, !us, PAWN, s, -1);
      n->at[s] = NONE;
    } else if (abs(from - to) == 16) {
      int s = (from + to) / 2;
      if (PAWN_HITS[us][s] & n->piece[!us][PAWN]) n->ep = s, n->key ^= KEY_EP[s];
    }
  } else if (kind == KING && abs(from - to) == 2) {
    int rook_from = to > from ? to + 1 : to - 2, rook_to = to > from ? to - 1 : to + 1;
    toggle(e, n, ch, us, ROOK, rook_from, -1);
    toggle(e, n, ch, us, ROOK, rook_to, 1);
    n->at[rook_from] = NONE, n->at[rook_to] = ROOK;
  }
  n->castle &= KEEPS[from] & KEEPS[to];
  n->key ^= KEY_CASTLE[b->castle] ^ KEY_CASTLE[n->castle] ^ KEY_TURN;
  n->turn = !us;
  if (attacked(n, FIRST(n->piece[us][KING]), !us)) return 0;
  if (e->net) update_cells(e->net, n, ch);
  return 1;
}

// ---- Reading positions and moves ------------------------------------------------------------

static int read_fen(const Engine *e, Board *b, const char *fen) {
  memset(b, 0, sizeof *b);
  memset(b->at, NONE, 64);
  int x = 0, y = 7;
  for (; *fen && *fen != ' '; fen++) {
    if (*fen == '/') {
      x = 0, y--;
    } else if (*fen >= '1' && *fen <= '8') {
      x += *fen - '0';
    } else {
      const char *names = "pnbrqkPNBRQK", *hit = strchr(names, *fen);
      if (!hit || x > 7 || y < 0) return 0;
      int i = (int)(hit - names), s = y * 8 + x++;
      toggle(e, b, NULL, i < 6 ? BLACK : WHITE, i % 6, s, 1);
      b->at[s] = i % 6;
    }
  }
  if (COUNT(b->piece[0][KING]) != 1 || COUNT(b->piece[1][KING]) != 1) return 0;
  char turn = 'w', rights[8] = "-", ep[4] = "-";
  sscanf(fen, " %c %7s %3s %d", &turn, rights, ep, &b->clock);
  b->turn = turn == 'b';
  for (char *r = rights; *r; r++) b->castle |= *r == 'K' ? 1 : *r == 'Q' ? 2 : *r == 'k' ? 4 : *r == 'q' ? 8 : 0;
  b->ep = -1;
  if (ep[0] != '-') {
    int s = (ep[1] - '1') * 8 + ep[0] - 'a';
    if (s >= 0 && s < 64 && PAWN_HITS[!b->turn][s] & b->piece[b->turn][PAWN]) b->ep = s, b->key ^= KEY_EP[s];
  }
  b->key ^= KEY_CASTLE[b->castle] ^ (b->turn ? KEY_TURN : 0);
  if (e->net) fill_cells(e->net, b);
  return 1;
}

static void write_move(Move m, char *out) {
  out[0] = 'a' + (FROM(m) & 7), out[1] = '1' + (FROM(m) >> 3), out[2] = 'a' + (TO(m) & 7), out[3] = '1' + (TO(m) >> 3);
  out[4] = PROMO(m) ? "pnbrq"[PROMO(m)] : 0, out[5] = 0;
}

static int legal_moves(const Engine *e, const Board *b, Move *out) {
  Move all[MAX_MOVES];
  Board next;
  int n = list_moves(b, all, 0), kept = 0;
  for (int i = 0; i < n; i++)
    if (play(e, b, &next, all[i])) out[kept++] = all[i];
  return kept;
}

// Reads the next move in `text`. Returns 0 at the end or if it isn't legal here.
static Move read_move(const Engine *e, const Board *b, const char **text) {
  char word[8] = "", name[8];
  int used = 0;
  if (sscanf(*text, " %7s%n", word, &used) != 1) return 0;
  *text += used;
  Move legal[MAX_MOVES];
  for (int i = legal_moves(e, b, legal) - 1; i >= 0; i--) {
    write_move(legal[i], name);
    if (!strcmp(name, word)) return legal[i];
  }
  return 0;
}

// Sets up a game: where it started and the moves since. Earlier positions matter for repetition.
static int read_game(Engine *e, Board *b, const char *fen, const char *moves) {
  if (!read_fen(e, b, fen)) return 0;
  e->now = 0;
  e->past[e->now++] = b->key;
  while (*moves == ' ') moves++;
  while (*moves) {
    Board next;
    Move m = read_move(e, b, &moves);
    if (!m || e->now >= MAX_GAME) return 0;
    play(e, b, &next, m);
    *b = next;
    e->past[e->now++] = b->key;
    while (*moves == ' ') moves++;
  }
  return 1;
}

// ---- Thinking -------------------------------------------------------------------------------

static double seconds_now(void) {
  struct timespec t;
  clock_gettime(CLOCK_MONOTONIC, &t);
  return t.tv_sec + t.tv_nsec * 1e-9;
}

static int out_of_time(Engine *e) {
  if ((++e->nodes & 1023) == 0 && seconds_now() > e->end) WRITE(e->stop, 1);
  if (e->limit && e->nodes >= e->limit) WRITE(e->stop, 1);
  if (e->boss && (e->nodes & 63) == 0 && READ(e->boss->stop)) e->stop = 1;
  return e->stop;
}

// The rules call it a draw when neither side has enough left to give checkmate.
static int too_few_pieces(const Board *b) {
  for (int c = 0; c < 2; c++)
    if (b->piece[c][PAWN] | b->piece[c][ROOK] | b->piece[c][QUEEN]) return 0;
  U64 knights = b->piece[0][KNIGHT] | b->piece[1][KNIGHT], bishops = b->piece[0][BISHOP] | b->piece[1][BISHOP];
  if (COUNT(knights | bishops) <= 1) return 1;
  const U64 dark = 0xAA55AA55AA55AA55ULL;
  return !knights && (!(bishops & dark) || !(bishops & ~dark));
}

static int is_draw(const Engine *e, const Board *b) {
  if (too_few_pieces(b)) return 1;
  for (int back = 4; back <= b->clock && back < e->now; back += 2)
    if (e->past[e->now - 1 - back] == b->key) return 1;
  return 0;
}

// What is left after every worthwhile capture on one square, using the brain's own piece values.
static int trade(const Engine *e, const Board *b, Move m) {
  int s = TO(m), us = b->turn, depth = 0, gain[32], next = b->at[FROM(m)];
  U64 all = (b->side[0] | b->side[1]) ^ BIT(FROM(m));
  gain[0] = e->worth[b->at[s]];
  if (is_en_passant(b, m)) gain[0] = e->worth[PAWN], all ^= BIT(us == WHITE ? s - 8 : s + 8);
  if (PROMO(m)) gain[0] += e->worth[PROMO(m)] - e->worth[PAWN], next = PROMO(m);
  U64 straights = b->piece[0][ROOK] | b->piece[1][ROOK] | b->piece[0][QUEEN] | b->piece[1][QUEEN];
  U64 diagonals = b->piece[0][BISHOP] | b->piece[1][BISHOP] | b->piece[0][QUEEN] | b->piece[1][QUEEN];
  for (int side = !us; depth < 31; side = !side) {
    const U64 *p = b->piece[side];
    U64 who = 0, hitters = (PAWN_HITS[!side][s] & p[PAWN]) | (KNIGHT_TO[s] & p[KNIGHT]) | (KING_TO[s] & p[KING]);
    hitters |= ((straight(s, all) & straights) | (diagonal(s, all) & diagonals)) & b->side[side];
    hitters &= all;
    if (!hitters) break;
    int best = NONE;
    for (int k = PAWN; k <= KING; k++)
      if (hitters & p[k] && (best == NONE || e->worth[k] < e->worth[best])) best = k, who = hitters & p[k];
    depth++;
    gain[depth] = e->worth[next] - gain[depth - 1];
    next = best;
    all ^= who & -who;
  }
  while (depth) {
    int keep = -gain[depth] < gain[depth - 1] ? -gain[depth] : gain[depth - 1];
    gain[--depth] = keep;
  }
  return gain[0];
}

typedef struct {
  Move move;
  int promise;
} Choice;

static inline void best_first(Choice *c, int i, int n) {
  int top = i;
  for (int j = i + 1; j < n; j++)
    if (c[j].promise > c[top].promise) top = j;
  Choice t = c[i];
  c[i] = c[top], c[top] = t;
}

#define GOOD 100000000 // moves that win something go before quiet ones, and those before moves that lose something

static int promise(const Engine *e, const Board *b, Move m, Move first, int ply) {
  if (m == first) return 2 * GOOD;
  if (!is_quiet(b, m)) {
    int gain = trade(e, b, m), prize = e->worth[b->at[TO(m)]];
    return gain >= 0 ? GOOD + gain * 8 + prize : -GOOD + gain;
  }
  if (m == e->killers[ply][0]) return GOOD - 1;
  if (m == e->killers[ply][1]) return GOOD - 2;
  return e->history[b->turn][FROM(m)][TO(m)];
}

// Follows captures until things are calm, so it never judges a position halfway through a trade.
static int settle(Engine *e, const Board *b, int alpha, int beta, int ply) {
  if (out_of_time(e)) return 0;
  if (is_draw(e, b)) return 0;
  int check = in_check(b), stand = judge(e, b), best = -INF;
  if (ply >= MAX_PLY - 1) return stand;
  Move moves[MAX_MOVES];
  if (!check) {
    // Stalemate is part of the rules, so it is seen even here. It is only possible with few moves left.
    if (COUNT(b->side[b->turn]) <= 6 && !legal_moves(e, b, moves)) return 0;
    if (stand >= beta) return stand;
    best = stand;
    if (stand > alpha) alpha = stand;
  }
  Choice c[MAX_MOVES];
  int n = list_moves(b, moves, !check), played = 0;
  for (int i = 0; i < n; i++) c[i] = (Choice){moves[i], promise(e, b, moves[i], 0, ply)};
  for (int i = 0; i < n; i++) {
    best_first(c, i, n);
    if (!check && c[i].promise < 0) break; // only captures that lose something are left
    Board next;
    if (!play(e, b, &next, c[i].move)) continue;
    played++;
    e->past[e->now++] = next.key;
    int score = -settle(e, &next, -beta, -alpha, ply + 1);
    e->now--;
    if (e->stop) return 0;
    if (score > best) best = score;
    if (score > alpha) alpha = score;
    if (alpha >= beta) break;
  }
  return check && !played ? ply - MATE : best;
}

static int search(Engine *e, const Board *b, int depth, int alpha, int beta, int ply, int may_pass) {
  int check = in_check(b);
  if (check) depth++;
  if (depth <= 0) return settle(e, b, alpha, beta, ply);
  if (out_of_time(e)) return 0;
  if (is_draw(e, b)) return 0;
  Move moves[MAX_MOVES];
  if (b->clock >= 100) return check && !legal_moves(e, b, moves) ? ply - MATE : 0;
  if (ply >= MAX_PLY - 1) return judge(e, b);
  // A quicker mate was already found elsewhere.
  if (alpha < ply - MATE) alpha = ply - MATE;
  if (beta > MATE - ply - 1) beta = MATE - ply - 1;
  if (alpha >= beta) return alpha;

  int wide = beta - alpha > 1, stand = judge(e, b);
  e->evals[ply] = check ? -INF : stand;
  int better = !check && ply >= 2 && stand > e->evals[ply - 2]; // things are going the right way
  Memory *place = &e->memory[b->key & e->mask];
  Fact known = {0};
  U64 lock = READ(place->lock), raw = READ(place->fact);
  Move first = 0;
  if ((lock ^ raw) == b->key) {
    memcpy(&known, &raw, sizeof known);
    first = known.move;
    int score = known.score;
    if (score > WON) score -= ply; // mates are remembered as a distance from this position
    if (score < -WON) score += ply;
    if (!wide && known.kind && known.depth >= depth && (known.kind == EXACT || (known.kind == AT_LEAST ? score >= beta : score <= alpha))) return score;
  }

  if (!wide && !check && abs(beta) < WON) {
    // So far ahead that a short look is enough.
    if (depth <= 6 && stand - e->margin * (depth - better) >= beta) return stand;
    // If it is still winning after giving the other side a free move, a real move will do at least as well.
    U64 others = b->side[b->turn] ^ b->piece[b->turn][PAWN] ^ b->piece[b->turn][KING];
    if (may_pass && depth >= 3 && stand >= beta && others) {
      Board next = *b;
      if (b->ep >= 0) next.key ^= KEY_EP[b->ep];
      next.ep = -1, next.turn = !b->turn, next.key ^= KEY_TURN, next.clock = 0;
      e->past[e->now++] = next.key;
      int score = -search(e, &next, depth - 3 - depth / 4, -beta, -beta + 1, ply + 1, 0);
      e->now--;
      if (e->stop) return 0;
      if (score >= beta) return score > WON ? beta : score;
    }
  }
  if (!first && depth >= 5) depth--; // nothing remembered to start from: a shallower look will find a first move

  Choice c[MAX_MOVES];
  int n = list_moves(b, moves, 0), played = 0, best = -INF, low = alpha, quiets = 0;
  Move best_move = 0, tried[MAX_MOVES];
  for (int i = 0; i < n; i++) c[i] = (Choice){moves[i], promise(e, b, moves[i], first, ply)};
  for (int i = 0; i < n; i++) {
    best_first(c, i, n);
    Move m = c[i].move;
    int quiet = is_quiet(b, m);
    if (!wide && !check && quiet && best > -WON && depth <= 4 && quiets > (3 + 2 * depth * depth) / (better ? 1 : 2)) continue;
    // So far behind that a quiet move won't be enough.
    if (!wide && !check && quiet && best > -WON && depth <= 6 && stand + e->margin * 3 / 2 * (depth + 1) <= alpha) continue;
    Board next;
    if (!play(e, b, &next, m)) continue;
    e->past[e->now++] = next.key;
    int score;
    if (!played) {
      score = -search(e, &next, depth - 1, -beta, -alpha, ply + 1, 1);
    } else {
      int less = 0;
      if (depth >= 3 && played >= 3 && !check && c[i].promise < GOOD - 2 && !in_check(&next)) {
        less = REDUCE[depth < 64 ? depth : 63][played < 64 ? played : 63] - wide;
        if (less > depth - 2) less = depth - 2;
        if (less < 0) less = 0;
      }
      score = -search(e, &next, depth - 1 - less, -alpha - 1, -alpha, ply + 1, 1);
      if (less && score > alpha) score = -search(e, &next, depth - 1, -alpha - 1, -alpha, ply + 1, 1);
      if (score > alpha && score < beta) score = -search(e, &next, depth - 1, -beta, -alpha, ply + 1, 1);
    }
    e->now--;
    if (e->stop) return 0;
    played++;
    if (quiet) tried[quiets++] = m;
    if (score > best) best = score, best_move = m;
    if (score > alpha) alpha = score;
    if (alpha >= beta) {
      if (quiet) { // remember what worked: it is often good in similar positions
        if (e->killers[ply][0] != m) e->killers[ply][1] = e->killers[ply][0], e->killers[ply][0] = m;
        int bonus = depth * depth > 1200 ? 1200 : depth * depth;
        for (int q = 0; q < quiets; q++) {
          int *h = &e->history[b->turn][FROM(tried[q])][TO(tried[q])];
          *h += (tried[q] == m ? 16 : -16) * bonus - (int)((long long)*h * bonus / 1200);
        }
      }
      break;
    }
  }
  if (!played) return check ? ply - MATE : 0;
  int kept = best > WON ? best + ply : best < -WON ? best - ply : best;
  known = (Fact){kept, best <= low && first ? first : best_move, (int8_t)(depth > 127 ? 127 : depth), best >= beta ? AT_LEAST : best > low ? EXACT : AT_MOST};
  memcpy(&raw, &known, sizeof raw);
  WRITE(place->fact, raw);
  WRITE(place->lock, b->key ^ raw);
  return best;
}

static int look(Engine *e, const Board *b, Move *moves, int n, int depth, int alpha, int beta, Move *best) {
  int top = -INF;
  for (int i = 0; i < n; i++) {
    Board next;
    play(e, b, &next, moves[i]);
    e->past[e->now++] = next.key;
    int score = INF;
    if (i) score = -search(e, &next, depth - 1, -alpha - 1, -alpha, 1, 1);
    if (score > alpha) score = -search(e, &next, depth - 1, -beta, -alpha, 1, 1);
    e->now--;
    if (e->stop) break;
    if (score > top) {
      top = score;
      if (score > alpha) {
        alpha = score, *best = moves[i];
        memmove(moves + 1, moves, i * sizeof(Move)); // look at it first next time
        moves[0] = *best;
      }
      if (alpha >= beta) break;
    }
  }
  return top;
}

// ---- What thinker.py calls ------------------------------------------------------------------

Engine *engine_new(int megabytes) {
  prepare();
  Engine *e = calloc(1, sizeof *e);
  U64 size = 1;
  while (size * 2 * sizeof(Memory) <= (U64)megabytes << 20) size *= 2;
  if (e) e->memory = calloc(size, sizeof(Memory));
  if (!e || !e->memory) return free(e), NULL;
  e->mask = size - 1;
  return e;
}

void engine_free(Engine *e) {
  for (int i = 0; e && i < e->helping; i++) free(e->helpers[i]);
  if (e) free(e->memory), free(e->net);
  free(e);
}

// The brain: six piece values, then a value for each piece on each square, seen from white's side.
void engine_learn(Engine *e, const float *w) {
  int least = 0;
  for (int k = 0; k < 6; k++) {
    double sum = 0;
    for (int s = 0; s < 64; s++) {
      e->table[WHITE][k][s] = (int)lround((w[k] + w[6 + k * 64 + s]) * UNIT);
      e->table[BLACK][k][s ^ 56] = -e->table[WHITE][k][s];
      sum += e->table[WHITE][k][s];
    }
    e->worth[k] = sum / 64 > 1 ? (int)(sum / 64) : 1;
    if (k < KING && (!least || e->worth[k] < least)) least = e->worth[k];
  }
  e->worth[KING] = 100 * UNIT; // losing the king is losing the game
  e->worth[NONE] = 0;
  e->margin = least > 100 ? least : 100;
  memset(e->memory, 0, (e->mask + 1) * sizeof(Memory));
  memset(e->history, 0, sizeof e->history);
}

// Fills in the net from thinker.py's numbers, in the order of the struct.
int engine_net(Engine *e, const int16_t *numbers, const int32_t *base) {
  if (!e->net && !(e->net = malloc(sizeof(Net)))) return 0;
  memcpy(e->net->in, numbers, sizeof e->net->in);
  memcpy(e->net->bias, numbers + INPUTS * CELLS, sizeof e->net->bias);
  memcpy(e->net->out, numbers + (INPUTS + 1) * CELLS, sizeof e->net->out);
  memcpy(e->net->base, base, sizeof e->net->base);
  memset(e->table, 0, sizeof e->table); // the net replaces the piece-and-square values. They still order captures
  memset(e->memory, 0, (e->mask + 1) * sizeof(Memory));
  return 1;
}

// Thinks on this many processor cores at once.
int engine_threads(Engine *e, int threads) {
  while (e->helping < threads - 1 && e->helping < MAX_THREADS) {
    if (!(e->helpers[e->helping] = calloc(1, sizeof *e))) return 0;
    e->helpers[e->helping++]->boss = e;
  }
  return 1;
}

// Looks deeper and deeper until time runs out. `choices` must be legal moves, at least one.
static Move think(Engine *e, const Board *b, Move *choices, int n, double seconds, int first, int max_depth, int *score, int *depth) {
  double start = seconds_now();
  Move best = choices[0];
  *score = *depth = 0;
  e->nodes = 0;
  e->end = start + seconds;
  memset(e->killers, 0, sizeof e->killers);
  for (int c = 0; c < 2; c++)
    for (int i = 0; i < 4096; i++) e->history[c][i / 64][i % 64] /= 8;
  if (max_depth > 100) max_depth = 100;
  for (int d = first; d <= max_depth; d++) {
    int width = d >= 5 && *depth ? e->margin / 2 : INF, low = d >= 5 && *depth ? *score - width : -INF, high = d >= 5 && *depth ? *score + width : INF, result;
    for (;;) { // expect about the same score as last time, and look again if it's a surprise
      result = look(e, b, choices, n, d, low, high, &best);
      if (e->stop || (result > low && result < high)) break;
      width *= 3;
      if (result <= low) low = width > 20 * UNIT ? -INF : result - width;
      if (result >= high) high = width > 20 * UNIT ? INF : result + width;
    }
    if (e->stop) break;
    *score = result, *depth = d;
    if (abs(result) > WON && MATE - abs(result) <= d) break; // nothing left to find
    if (seconds_now() - start > seconds * 0.6) break; // no time to finish another look
  }
  return best;
}

typedef struct {
  Engine *e;
  const Board *b;
  Move choices[MAX_MOVES];
  int n, first;
} Job;

static void *help(void *arg) {
  Job *job = arg;
  int score, depth;
  think(job->e, job->b, job->choices, job->n, 1e9, job->first, 100, &score, &depth);
  return NULL;
}

// Has the helpers look at the same position. What they find is in the shared memory, which lets the boss see further.
static Move think_together(Engine *e, const Board *b, Move *choices, int n, double seconds, int max_depth, int *score, int *depth) {
  pthread_t ids[MAX_THREADS];
  Job jobs[MAX_THREADS];
  int started = 0;
  e->stop = 0;
  for (; started < e->helping; started++) {
    Engine *h = e->helpers[started];
    memcpy(h->table, e->table, sizeof h->table);
    memcpy(h->worth, e->worth, sizeof h->worth);
    memcpy(h->past, e->past, e->now * sizeof *h->past);
    h->margin = e->margin, h->memory = e->memory, h->mask = e->mask, h->net = e->net, h->now = e->now, h->stop = 0;
    jobs[started] = (Job){.e = h, .b = b, .n = n, .first = 1 + started % 2};
    memcpy(jobs[started].choices, choices, n * sizeof *choices);
    if (pthread_create(&ids[started], NULL, help, &jobs[started])) break;
  }
  Move best = think(e, b, choices, n, seconds, 1, max_depth, score, depth);
  WRITE(e->stop, 1);
  for (int i = 0; i < started; i++) pthread_join(ids[i], NULL), e->nodes += e->helpers[i]->nodes;
  return best;
}

// Finds a move. `only` limits the choice (empty for any). Writes the move, and returns 0 if it can't read the game.
int engine_choose(Engine *e, const char *fen, const char *moves, const char *only, double seconds, int max_depth, unsigned seed, char *move, int *score, int *depth, long long *nodes) {
  Board b;
  double start = seconds_now();
  if (!read_game(e, &b, fen, moves)) return 0;
  Move choices[MAX_MOVES], best;
  int n = legal_moves(e, &b, choices);
  if (*only) {
    n = 0;
    while ((best = read_move(e, &b, &only))) choices[n++] = best;
  }
  if (!n) return 0;
  for (int i = n - 1; i > 0; i--) { // equal moves are a coin toss, so games don't repeat
    seed = seed * 1103515245u + 12345u;
    int j = (seed >> 16) % (i + 1);
    Move t = choices[i];
    choices[i] = choices[j], choices[j] = t;
  }
  best = choices[0];
  *score = *depth = 0;
  e->nodes = 0;
  if (n > 1) best = think_together(e, &b, choices, n, seconds - (seconds_now() - start), max_depth, score, depth);
  *nodes = e->nodes;
  write_move(best, move);
  return 1;
}

void engine_limit(Engine *e, long long nodes) { e->limit = nodes; }

// For the tests: the brain's score for white, and the number of lines of legal play `depth` moves long.
int engine_value(Engine *e, const char *fen, const char *moves) {
  Board b;
  if (!read_game(e, &b, fen, moves)) return -INF;
  return b.turn == WHITE ? judge(e, &b) : -judge(e, &b);
}

static long long count_lines(const Engine *e, const Board *b, int depth) {
  Move moves[MAX_MOVES];
  int n = legal_moves(e, b, moves);
  if (depth <= 1) return depth ? n : 1;
  long long total = 0;
  for (int i = 0; i < n; i++) {
    Board next;
    play(e, b, &next, moves[i]);
    total += count_lines(e, &next, depth - 1);
  }
  return total;
}

long long engine_count(Engine *e, const char *fen, int depth) {
  Board b;
  return read_fen(e, &b, fen) ? count_lines(e, &b, depth) : -1;
}
