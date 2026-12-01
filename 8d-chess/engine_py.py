#!/usr/bin/env python3
"""
8D Multi-Player Chess Engine  —  v3.0
======================================
Board and rules exactly matching 8d-chess-v43.html:

  Board: 8^8 hypercube — axes [X, Y, Z, W, V, U, T, S], each 0-7.
  X (dim 0): column along the back rank (0=Rook … 7=Rook).
  Y-S (dims 1-7): corner address — each is 0 or 7 based on bit of player id.

  Player P home corner:
    [0,  (P&1)?7:0,  (P&2)?7:0,  (P&4)?7:0,  (P&8)?7:0,
         (P&16)?7:0, (P&32)?7:0, (P&64)?7:0 ]

  Back rank  (X=0..7 along home corner): R N B Q K B N R
  Pawns: placed one step toward each unique opponent direction,
         along the full X axis.  Each pawn stores its dir vector.

  Move rules (from getLegal()):
    Rook   — slides along exactly 1 axis.
    Bishop — slides along ≥2 axes simultaneously (equal step size per axis).
             Limited to MAX_DIAG_PAIRS pairs (12 for 8D) matching original.
    Queen  — Rook + Bishop.
    Knight — 2 squares in one axis, 1 in another (all axis combos).
    King   — 1 square axial OR diagonal (limited to MAX_K_PAIRS=8 for 8D).
    Pawn   — 1 forward along dir (2 from start), captures perpendicular+forward.

Port: 8766
"""

import itertools, json, os, random, secrets, sys, threading, multiprocessing, time
from http.server import HTTPServer, BaseHTTPRequestHandler
from socketserver import ThreadingMixIn
from itertools import product

PORT     = 8766
NDIM     = 8
BSIZE    = 8   # board size per dimension (0 .. 7)
BACK_RANK      = ['R','N','B','Q','K','B','N','R']
RAND_PIECES    = ['Q','N','B','R']   # piece pool for randomised armies (no king)
ARMY_LOG_PATH  = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'army_log.jsonl')

# 128 data-optimised armies for 8D — derived from survival analysis across random games.
# Groups: 3Q2R1B1N (40), 4Q2R1B0N (20), 3Q3R1B0N (18), 4Q1R1B1N (14),
#         3Q2R2B0N (12), 5Q1R1B0N (12), 4Q2R0B1N (8), 2Q2R1B2N (4)
PRESET_ARMIES = [
    ['K','R','B','Q','Q','Q','N','R'],  # P1
    ['R','K','Q','Q','Q','B','N','R'],  # P2
    ['Q','N','B','Q','K','Q','R','R'],  # P3
    ['B','K','N','Q','Q','R','R','Q'],  # P4
    ['B','Q','N','R','Q','K','Q','R'],  # P5
    ['Q','K','B','R','Q','N','R','Q'],  # P6
    ['B','R','K','Q','R','Q','Q','N'],  # P7
    ['N','Q','B','K','R','R','Q','Q'],  # P8
    ['N','Q','Q','Q','R','R','K','B'],  # P9
    ['Q','R','Q','N','Q','R','B','K'],  # P10
    ['Q','K','R','N','Q','Q','B','R'],  # P11
    ['B','Q','N','K','R','Q','R','Q'],  # P12
    ['K','Q','Q','Q','N','B','R','R'],  # P13
    ['N','B','Q','R','Q','Q','R','K'],  # P14
    ['Q','Q','R','Q','B','K','R','N'],  # P15
    ['Q','K','Q','Q','R','N','B','R'],  # P16
    ['Q','K','Q','B','N','R','Q','R'],  # P17
    ['K','N','Q','R','Q','R','Q','B'],  # P18
    ['Q','R','R','N','Q','Q','K','B'],  # P19
    ['R','Q','R','Q','Q','B','N','K'],  # P20
    ['R','Q','Q','N','K','Q','R','B'],  # P21
    ['Q','Q','R','K','B','R','Q','N'],  # P22
    ['R','Q','Q','R','Q','B','N','K'],  # P23
    ['Q','N','Q','B','Q','R','K','R'],  # P24
    ['K','B','R','R','Q','Q','Q','N'],  # P25
    ['R','Q','K','Q','Q','N','B','R'],  # P26
    ['Q','N','R','Q','K','Q','R','B'],  # P27
    ['R','R','Q','K','Q','B','Q','N'],  # P28
    ['Q','R','K','Q','R','N','Q','B'],  # P29
    ['N','Q','K','Q','R','B','R','Q'],  # P30
    ['K','N','Q','B','R','Q','R','Q'],  # P31
    ['R','N','Q','K','R','Q','Q','B'],  # P32
    ['B','R','N','Q','Q','Q','R','K'],  # P33
    ['R','R','N','Q','Q','B','K','Q'],  # P34
    ['B','N','R','R','Q','Q','Q','K'],  # P35
    ['Q','R','B','R','K','N','Q','Q'],  # P36
    ['N','Q','B','R','Q','K','Q','R'],  # P37
    ['Q','Q','B','K','R','N','Q','R'],  # P38
    ['Q','Q','N','R','R','K','B','Q'],  # P39
    ['R','Q','Q','B','K','R','Q','N'],  # P40
    ['Q','Q','Q','R','Q','B','R','K'],  # P41
    ['K','B','R','R','Q','Q','Q','Q'],  # P42
    ['Q','Q','Q','R','B','R','Q','K'],  # P43
    ['Q','R','Q','B','R','K','Q','Q'],  # P44
    ['Q','R','K','Q','Q','R','B','Q'],  # P45
    ['R','Q','Q','Q','B','K','R','Q'],  # P46
    ['K','Q','Q','R','R','Q','Q','B'],  # P47
    ['Q','Q','Q','K','Q','R','R','B'],  # P48
    ['K','Q','Q','Q','R','Q','B','R'],  # P49
    ['Q','Q','B','Q','Q','R','K','R'],  # P50
    ['K','Q','R','B','Q','Q','R','Q'],  # P51
    ['B','R','Q','R','Q','K','Q','Q'],  # P52
    ['Q','Q','R','Q','Q','R','K','B'],  # P53
    ['Q','Q','K','R','R','Q','Q','B'],  # P54
    ['Q','R','Q','K','R','Q','B','Q'],  # P55
    ['Q','Q','R','Q','Q','K','B','R'],  # P56
    ['Q','Q','Q','B','R','Q','K','R'],  # P57
    ['K','Q','R','Q','R','Q','Q','B'],  # P58
    ['Q','Q','R','K','Q','B','Q','R'],  # P59
    ['Q','Q','K','R','Q','R','Q','B'],  # P60
    ['R','Q','Q','B','R','Q','R','K'],  # P61
    ['K','R','R','Q','Q','B','Q','R'],  # P62
    ['Q','R','R','B','Q','R','K','Q'],  # P63
    ['R','Q','R','Q','K','R','Q','B'],  # P64
    ['R','B','Q','K','R','R','Q','Q'],  # P65
    ['R','B','Q','R','Q','K','Q','R'],  # P66
    ['R','R','K','Q','B','Q','Q','R'],  # P67
    ['K','R','B','Q','R','Q','R','Q'],  # P68
    ['R','R','Q','B','Q','K','R','Q'],  # P69
    ['R','R','R','B','Q','K','Q','Q'],  # P70
    ['R','K','R','Q','B','Q','Q','R'],  # P71
    ['R','R','K','Q','Q','B','R','Q'],  # P72
    ['R','Q','B','K','R','Q','R','Q'],  # P73
    ['K','R','R','Q','Q','R','Q','B'],  # P74
    ['K','B','Q','Q','R','R','R','Q'],  # P75
    ['K','Q','R','R','Q','Q','R','B'],  # P76
    ['Q','Q','R','B','R','Q','K','R'],  # P77
    ['Q','R','R','K','B','Q','Q','R'],  # P78
    ['N','Q','B','K','Q','Q','R','Q'],  # P79
    ['Q','B','Q','N','Q','Q','R','K'],  # P80
    ['Q','R','Q','Q','Q','K','N','B'],  # P81
    ['Q','N','B','Q','Q','Q','K','R'],  # P82
    ['R','B','Q','K','Q','Q','N','Q'],  # P83
    ['R','Q','Q','B','Q','K','N','Q'],  # P84
    ['R','Q','Q','Q','B','K','N','Q'],  # P85
    ['Q','B','N','Q','Q','K','Q','R'],  # P86
    ['N','Q','K','R','Q','B','Q','Q'],  # P87
    ['B','N','R','Q','K','Q','Q','Q'],  # P88
    ['N','Q','R','Q','Q','Q','K','B'],  # P89
    ['Q','N','Q','K','Q','R','B','Q'],  # P90
    ['Q','Q','K','Q','B','N','R','Q'],  # P91
    ['R','Q','N','Q','B','Q','K','Q'],  # P92
    ['R','R','Q','K','Q','B','B','Q'],  # P93
    ['K','R','B','Q','Q','B','Q','R'],  # P94
    ['B','R','Q','K','Q','Q','B','R'],  # P95
    ['Q','Q','B','Q','K','R','R','B'],  # P96
    ['Q','Q','B','Q','R','K','B','R'],  # P97
    ['Q','K','Q','B','B','Q','R','R'],  # P98
    ['B','Q','B','R','K','R','Q','Q'],  # P99
    ['K','Q','B','Q','R','Q','R','B'],  # P100
    ['Q','B','Q','K','R','R','Q','B'],  # P101
    ['R','B','Q','R','B','K','Q','Q'],  # P102
    ['Q','R','R','Q','K','B','B','Q'],  # P103
    ['Q','R','Q','B','K','Q','R','B'],  # P104
    ['Q','R','B','Q','K','Q','Q','Q'],  # P105
    ['R','K','Q','Q','Q','Q','Q','B'],  # P106
    ['Q','B','Q','R','Q','Q','Q','K'],  # P107
    ['Q','Q','K','Q','Q','R','Q','B'],  # P108
    ['Q','Q','K','R','Q','B','Q','Q'],  # P109
    ['Q','R','Q','K','B','Q','Q','Q'],  # P110
    ['Q','Q','B','Q','Q','R','K','Q'],  # P111
    ['Q','Q','Q','K','Q','R','B','Q'],  # P112
    ['K','B','Q','R','Q','Q','Q','Q'],  # P113
    ['B','Q','Q','R','Q','Q','Q','K'],  # P114
    ['B','Q','Q','Q','Q','R','Q','K'],  # P115
    ['R','Q','B','Q','K','Q','Q','Q'],  # P116
    ['N','Q','Q','Q','R','Q','R','K'],  # P117
    ['Q','Q','R','Q','N','Q','R','K'],  # P118
    ['N','Q','R','Q','K','R','Q','Q'],  # P119
    ['Q','Q','R','Q','N','R','K','Q'],  # P120
    ['Q','N','Q','K','R','Q','R','Q'],  # P121
    ['R','K','Q','R','Q','Q','Q','N'],  # P122
    ['Q','Q','N','Q','K','R','R','Q'],  # P123
    ['R','N','Q','R','Q','K','Q','Q'],  # P124
    ['Q','N','B','K','R','N','Q','R'],  # P125
    ['R','N','Q','K','R','N','B','Q'],  # P126
    ['R','R','N','Q','B','Q','N','K'],  # P127
    ['Q','R','K','B','Q','N','R','N'],  # P128
]
FULL_NAME = {
    'R':'Rook','N':'Knight','B':'Bishop','Q':'Queen','K':'King','P':'Pawn',
    'S':'SuperKnight','Z':'Zebra','NR':'Knightrider','ZR':'Zebrarider',
    # Existing super horses
    'SN':'SuperKnight(3,4)','SNR':'SuperKnightRider','SZ':'SuperZebra','SZR':'SuperZebraRider',
    # ── New horse variants (sim B expansion) ──────────────────────────────────
    # 2D pure leapers
    'CA':'Camel',       # (3,1) leaper
    'GI':'Giraffe',     # (4,1) leaper
    'LK':'Longknight',  # (3,2) leaper
    'AN':'Antelope',    # (4,3) leaper
    'HA':'Hawk',        # (5,2) leaper
    'CR':'Crane',       # (5,3) leaper
    'DG':'Dragon',      # (5,4) leaper
    'MO':'Moa',         # (6,1) leaper
    # 2D riders (repeated leaps, blockable)
    'CAR':'Camelrider',      # (3,1) slider
    'GIR':'Girafferider',    # (4,1) slider
    'LKR':'Longknightrider', # (3,2) slider
    'ANR':'Anteloperider',   # (4,3) slider
    # 3D pure leapers (jump across 3 dimensions simultaneously)
    'TR1':'Tripper',    # (2,1,1) 3D leaper
    'TR2':'Trilobite',  # (2,2,1) 3D leaper
    'TR3':'Trebuchet',  # (3,2,1) 3D leaper
    'TR4':'Trilby',     # (3,1,1) 3D leaper
}
MAX_DIAG_PAIRS = 12   # matches original: capped for na>4
MAX_K_PAIRS    = 8    # matches original king diagonal cap for high dims

# Piece values for MVV-LVA scoring and weighted piece selection.
# Major pieces are upweighted ~100-500× relative to Pawns so the AI picks
# them proportionally despite Pawns making up ~99% of the army in 8D.
PIECE_VAL  = {
    'K':10000, 'Q':900, 'R':500, 'B':320, 'N':300,
    'S':1400,  'Z':350, 'NR':650, 'ZR':750, 'P':100,
    'SN':400,  'SNR':700, 'SZ':380, 'SZR':780,
    # New 2D leapers
    'CA':310, 'GI':290, 'LK':340, 'AN':380, 'HA':355, 'CR':360, 'DG':375, 'MO':270,
    # New 2D riders
    'CAR':640, 'GIR':600, 'LKR':680, 'ANR':740,
    # New 3D leapers
    'TR1':480, 'TR2':500, 'TR3':540, 'TR4':490,
}
# Selection weight (separate from material value so King isn't always moved)
PIECE_SEL_WEIGHT = {
    'K':50,  'Q':400, 'R':250, 'B':150, 'N':150,
    'S':500, 'Z':175, 'NR':175, 'ZR':200, 'P':1,
    'SN':175, 'SNR':175, 'SZ':175, 'SZR':200,
    # New 2D leapers
    'CA':155, 'GI':145, 'LK':165, 'AN':180, 'HA':170, 'CR':170, 'DG':175, 'MO':140,
    # New 2D riders
    'CAR':190, 'GIR':185, 'LKR':195, 'ANR':205,
    # New 3D leapers
    'TR1':220, 'TR2':225, 'TR3':235, 'TR4':220,
}

# ── Genome piece pool (all non-King pieces available in genetic armies) ───────
GENOME_PIECE_POOL = (
    ['Q','R','B','N','S','Z','NR','ZR','SN','SNR','SZ','SZR'] +
    [f'R{i}' for i in range(1, 8)] +   # R1..R7 (range-limited rooks)
    [f'B{i}' for i in range(1, 8)] +   # B1..B7 (range-limited bishops)
    [f'Q{i}' for i in range(1, 8)]     # Q1..Q7 (range-limited queens)
)  # 33 piece types total

def _pval(ptype):
    """Piece value handling compound types (R3, B5, Q2, PP, A, V, W, X …)."""
    if len(ptype) > 1 and ptype[1:].isdigit():
        base = ptype[0]
        rng  = int(ptype[1:])
        return max(50, round(PIECE_VAL.get(base, 100) * rng / BSIZE))
    return PIECE_VAL.get(ptype, 100)

def _psel(ptype):
    """Selection weight for compound / new piece types."""
    if len(ptype) > 1 and ptype[1:].isdigit():
        base = ptype[0]
        rng  = int(ptype[1:])
        return max(20, round(PIECE_SEL_WEIGHT.get(base, 1) * rng / BSIZE))
    return PIECE_SEL_WEIGHT.get(ptype, 1)

def _random_genome():
    """Generate a random genome: 8 back-rank pieces + trait-based personality."""
    rank = [random.choice(GENOME_PIECE_POOL) for _ in range(BSIZE)]
    rank[random.randint(0, BSIZE - 1)] = 'K'
    return {
        'pieces':      rank,
        'personality': random_personality_traits(),  # {cap,hunt,guard,bold} each 1-8
    }

# ── Personality system ─────────────────────────────────────────────────────────
# Traits are integers 1–8 each:
#   cap      — capture hunger      (1=pacifist,  8=hyper-aggressive)
#   hunt     — king targeting      (1=ignore,    8=laser-focus)
#   guard    — self-preservation   (1=suicidal,  8=fortress)
#   bold     — advance aggression  (1=retreat,   8=charge)
#   alliance — cooperation drive   (1=lone wolf, 8=eager to ally)
#
# Conversion to AI multipliers used by _score_worker:
#   cap_weight    = cap   / 4.0            (4→1.0, 8→2.0)
#   king_hunt     = hunt  * 0.75           (4→3.0, 8→6.0)
#   self_preserve = guard / 4.0            (4→1.0, 8→2.0)
#   advance       = bold  / 4.0            (4→1.0, 8→2.0)
#   stride_target = stride (1→1 sq, 4→4 sq, 8→8 sq) — preferred move distance for sliders
#
# alliance is consumed directly by Game's diplomacy methods (_maybe_form_alliances
# etc.) rather than folded into _score_worker's multiplier dict — see "Alliances"
# section below.

TRAIT_NAMES = ['cap', 'hunt', 'guard', 'bold', 'revenge', 'bias', 'prey', 'stride', 'alliance',
               'ring_pref', 'chain_size_pref', 'max_bonds', 'chain_loyalty']
TRAIT_MIN, TRAIT_MAX = 1, 8
MAX_BONDS_MIN, MAX_BONDS_MAX = 0, 7   # max_bonds uses its own 0-7 range, not the usual 1-8

def traits_to_weights(t):
    """Convert a trait dict {cap,hunt,guard,bold,revenge,bias,prey,stride,alliance} (1-8) to AI multipliers."""
    return {
        'cap_weight':    t.get('cap',  4) / 4.0,
        'king_hunt':     t.get('hunt', 4) * 0.75,
        'self_preserve': t.get('guard',4) / 4.0,
        'advance':       t.get('bold', 4) / 4.0,
        # prey: target-value scaling exponent
        # prey=1 → 0.25 (weakly values high-range targets, near-equal selection)
        # prey=4 → 1.00 (standard MVV-LVA)
        # prey=8 → 2.00 (strongly prefers highest-range targets)
        'prey_power': max(0.25, min(2.0, 1.0 + (t.get('prey', 4) - 4) / 4.0)),
        # stride: preferred Chebyshev move distance for sliders/riders (Q,B,R,NR,ZR,SNR,SZR)
        # stride=1 → prefers 1-square crawl (S1/S2-style short-range moves)
        # stride=4 → prefers 4-square mid-range moves
        # stride=8 → prefers full-board sweeps
        'stride_target': t.get('stride', 4),
    }

def random_personality_traits():
    """Return a random trait dict with each value independently drawn 1–8
    (max_bonds is drawn 0–7 — it's a literal slot count, not a 1-8 weight)."""
    return {name: (random.randint(MAX_BONDS_MIN, MAX_BONDS_MAX) if name == 'max_bonds'
                    else random.randint(TRAIT_MIN, TRAIT_MAX))
            for name in TRAIT_NAMES}

# Named archetype presets — used by classic/qnqk cycle system (not genome mode).
# Each maps to a specific trait vector so the cycle system keeps working.
PERSONALITY_PRESETS = {
    'aggressive': {'cap': 7, 'hunt': 7, 'guard': 2, 'bold': 6, 'alliance': 2,
                   'ring_pref': 3, 'chain_size_pref': 3, 'max_bonds': 1, 'chain_loyalty': 1},
    'defensive':  {'cap': 3, 'hunt': 2, 'guard': 8, 'bold': 2, 'alliance': 6,
                   'ring_pref': 6, 'chain_size_pref': 5, 'max_bonds': 3, 'chain_loyalty': 6},
    'positional': {'cap': 4, 'hunt': 8, 'guard': 4, 'bold': 7, 'alliance': 5,
                   'ring_pref': 5, 'chain_size_pref': 4, 'max_bonds': 2, 'chain_loyalty': 3},
    'balanced':   {'cap': 4, 'hunt': 4, 'guard': 4, 'bold': 4, 'alliance': 4,
                   'ring_pref': 4, 'chain_size_pref': 4, 'max_bonds': 2, 'chain_loyalty': 3},
    'gambler':    {'cap': 8, 'hunt': 3, 'guard': 1, 'bold': 5, 'alliance': 1,
                   'ring_pref': 2, 'chain_size_pref': 2, 'max_bonds': 0, 'chain_loyalty': 1},
}
# Keep old name for code that iterates personality names
PERSONALITIES = {name: traits_to_weights(t) for name, t in PERSONALITY_PRESETS.items()}

# Evolved cycle — named presets used by non-genome (classic/qnqk) runs
PERSONALITY_CYCLE = ['gambler','balanced','defensive','gambler','balanced','defensive','gambler','positional','aggressive']

# ── Alliance system ────────────────────────────────────────────────────────────
# AI-only diplomacy: players may form temporary pairwise pacts, up to their own
# 'max_bonds' trait (0-7) simultaneously. A pact's two direct partners never
# capture or king-hunt each other; a player's 'chain_loyalty' trait extends that
# same protection outward to teammates further along their alliance network
# (chain_loyalty hops away), without requiring reciprocity. Cooperative fire
# converges on the weakest target outside a player's whole protected set.
# Spoils from a joint king capture split evenly between DIRECT partners only;
# an uneven split, or any capture of a direct partner (betrayal), dissolves
# that specific pact.
ALLIANCE_FORM_BASE_CHANCE     = 0.05   # per-candidate-per-turn roll, scaled by both players' alliance trait
ALLIANCE_COOLDOWN_TURNS       = 40     # turns before a broken pair can re-ally
ALLIANCE_GAIN_IMBALANCE_LIMIT = 4      # piece-count gain gap that dissolves a pact
SELF_PRESERVE_BREAK_CHANCE    = 0.05   # per-turn roll to prune a pact when a protected chain-mate isn't reciprocating
XENOPHOBIC_BREAK_CHANCE       = 0.10   # per-turn roll for a pure 'rr' species-loyalty player to prune a pact exposing it to another species

# Attrition: prevents permanent stalls (e.g. dense alliance networks with no
# legal targets) without artificially forcing chains to split. Once 1000
# turns pass with no capture anywhere in the game, every piece on the board
# risks dying of attrition each subsequent turn. If a king dies this way its
# owner's whole remaining army disappears (no transfer — just elimination).
ATTRITION_STALL_TURNS  = 1000   # turns with no capture before attrition kicks in
ATTRITION_DEATH_CHANCE = 1 / 10000   # per-piece, per-turn, once active

# Fallbacks for genomes/presets that predate these traits (e.g. legacy SIM W
# genomes) — chosen to reproduce the old fixed-cap-of-2, direct-only behavior.
ALLIANCE_MAX_BONDS_DEFAULT       = 2
ALLIANCE_RING_PREF_DEFAULT       = 4
ALLIANCE_CHAIN_SIZE_PREF_DEFAULT = 4
ALLIANCE_CHAIN_LOYALTY_DEFAULT   = 1

# "Cain points" — a player earns one each time they betray a pact by capturing
# an ally's piece. Every point further discounts how eagerly OTHER players are
# willing to ally with them afterward (reputation persists for the whole game,
# unlike the pact-specific cooldown above).
CAIN_TRUST_PENALTY = 0.5

# ── Engine config (runtime-adjustable via /config endpoint) ───────────────────
_DEFAULT_CLASSIC_CYCLE = ['gambler','balanced','defensive','gambler','balanced','defensive','gambler','positional','aggressive']
_DEFAULT_QNQK_CYCLE   = ['gambler','balanced','defensive','gambler','balanced','defensive','gambler','positional','aggressive']

ENGINE_CONFIG = {
    'personalities_enabled': True,
    'regicide_enabled':      True,
    'regicide_threshold':    32,    # alive players below which regicide activates
    # Per-army personality cycles — evolved independently each generation
    'classic_pers_cycle': _DEFAULT_CLASSIC_CYCLE[:],
    'qnqk_pers_cycle':    _DEFAULT_QNQK_CYCLE[:],
    # Genetic genome mode — set True to use/generate random per-player genomes
    'genome_mode':    False,
    'player_genomes': {},   # {str(pid): genome_dict} pre-loaded by genetic_runner
}

N_WORKERS  = 8    # parallel scoring workers
ENEMY_CHUNK = 16  # enemies per worker

def _piece_range(ptype):
    """Max Chebyshev move distance for a piece type.
    Ranged variants (R4, Q7, B2…) → their numeric suffix.
    Full-board sliders & riders      → BSIZE-1 (7).
    Jump pieces (N, SZ, Z…)          → their fixed cheb distance.
    """
    # Numeric suffix: R4→4, Q1→1, B7→7, SZ3→3, etc.
    # min 1 — range-0 pieces (R0) generate no slider moves so stride never fires,
    # but guard anyway to prevent division-by-zero in the scoring formula.
    digits = ''.join(c for c in ptype if c.isdigit())
    if digits:
        return max(1, int(digits))
    # Full-board sliders and riders
    if ptype in ('R', 'B', 'Q', 'NR', 'ZR', 'SNR', 'SZR'):
        return BSIZE - 1   # 7
    # Fixed-distance jumpers
    if ptype in ('N', 'SN'):   return 2   # (2,1,…) → cheb 2
    if ptype in ('Z',):        return 3   # (2,3,…) → cheb 3
    if ptype in ('SZ',):       return 3   # (3,3,…) → cheb 3
    if ptype in ('K', 'P'):    return 1
    return BSIZE - 1   # safe fallback

# ── Module-level parallel worker ──────────────────────────────────────────────
# Must be at module level so multiprocessing (spawn mode) can pickle it.
#
# Each worker receives a list of candidate moves and a cluster of ~16 enemy
# coords.  It scores every move against THAT cluster and returns its best pick.
# The main process ("chooser") then picks the best result across all 8 workers.
#
# move_entry format: (frm, to, target_type_or_None, target_pid_or_None, mover_type)

def _score_worker(args):
    moves, enemy_cluster, enemy_kings, my_king, seed, personality = args
    # Private RNG instance, NOT random.seed(). At dims>=5 these "workers" run
    # in-process (see _ai_turn_locked), so seeding the global module RNG here
    # reseeded the whole engine's randomness 8x per turn — with seeds drawn
    # from that same generator — which fed correlated values into alliance
    # formation, attrition and army generation. Those are the mechanics the
    # evolution experiment measures, so this mattered beyond tidiness.
    rng = random.Random(seed)

    # Accept either raw trait dict {cap,hunt,guard,bold,...} or pre-converted weights
    if 'cap' in personality:
        w = traits_to_weights(personality)
    else:
        w = personality
    cap_w   = w['cap_weight']
    hunt_w  = w['king_hunt']
    pres_w  = w['self_preserve']
    adv_w   = w['advance']
    prey_p   = w.get('prey_power',   1.0)  # 0.25–2.0; 1.0 = neutral MVV-LVA
    stride_t = w.get('stride_target', 4)  # 1–8; preferred move distance for sliders
    _PV_REF  = 50.0                        # floor: minimum piece value

    # Explicit loop, not `max(abs(a[i]-b[i]) for i in range(len(a)))`. This is
    # THE hot function of the whole engine — profiling an 8D/128-player board
    # showed 4.79M calls driving 43.1M generator iterations, ~60% of total
    # runtime. Dropping the generator + max() call overhead for a plain loop
    # over zip() is a large win and is exactly equivalent.
    def cheb(a, b):
        m = 0
        for x, y in zip(a, b):
            d = x - y
            if d < 0:
                d = -d
            if d > m:
                m = d
        return m

    best_cap = None   # (score, frm, to, ttype, tpid)
    best_pos = None   # (score, frm, to)

    # Distances measured FROM the move's origin depend only on `frm`, and the
    # candidate list is generated piece-by-piece, so a slider contributes many
    # consecutive moves sharing one origin. Computing them once per origin
    # instead of once per move removes ~half the distance work. Values are
    # integers, so reuse is bit-exact — no floating-point drift.
    _last_frm = None
    _before = _before_k = 0

    for (frm, to, ttype, tpid, mtype) in moves:
        if ttype is not None:
            # Prey-adjusted MVV-LVA: power-scale target value by prey_power
            # prey=4 (prey_p=1.0) → standard MVV-LVA; prey=8 → strongly prefer high-range
            # prey=1 → compressed value scale (near-equal preference across piece types)
            raw_pval = max(_pval(ttype), _PV_REF)
            adj_pval = _PV_REF + (raw_pval - _PV_REF) * prey_p
            score = adj_pval * 10 * cap_w - _pval(mtype)
            # King captures are the win condition — always prioritise them
            if ttype == 'K':
                score += 100000
            if best_cap is None or score > best_cap[0]:
                best_cap = (score, frm, to, ttype, tpid)
        else:
            score = 0
            # Recompute origin-distances only when the origin actually changes.
            if frm != _last_frm:
                _last_frm = frm
                _before   = min(cheb(frm, e) for e in enemy_cluster) if enemy_cluster else 0
                _before_k = min(cheb(frm, k) for k in enemy_kings)   if enemy_kings   else 0

            # Advance toward nearest enemy (any piece)
            if enemy_cluster:
                after  = min(cheb(to,  e) for e in enemy_cluster)
                score += (_before - after) * 0.5 * adv_w

            # Stronger bonus: advance specifically toward an enemy king
            if enemy_kings:
                after_k  = min(cheb(to,  k) for k in enemy_kings)
                score += (_before_k - after_k) * 3.0 * hunt_w

            # King-safety: if our king is already adjacent to an enemy,
            # reward moves that are our king moving away from danger.
            # danger_before is the same quantity as _before (nearest enemy to
            # the origin) — it used to be computed a second time here.
            # danger_after likewise equals `after`, but `after` only exists
            # when enemy_cluster is truthy, which this branch already requires.
            if my_king and mtype == 'K' and enemy_cluster:
                if _before <= 2:
                    score += (after - _before) * 4.0 * pres_w

            # Stride: score how well this move's distance matches the preferred stride target.
            # Applies only to sliders/riders (Q,B,R and NR/ZR/SNR/SZR variants).
            # Bonus +3 when move_dist == eff_t; falls to 0 at half-range off; -3 at max mismatch.
            # eff_t is capped to the piece's actual max range so a R1 piece (range=1) is never
            # penalised for "not sweeping far enough" — all its moves are already at max range.
            _base = mtype[0] if (len(mtype) > 1 and mtype[1:].isdigit()) else mtype
            if _base in ('Q', 'B', 'R') or mtype in ('NR', 'ZR', 'SNR', 'SZR'):
                move_dist = cheb(frm, to)
                max_r  = _piece_range(mtype)
                eff_t  = min(stride_t, max_r)   # can't prefer a distance the piece can't reach
                score += (1.0 - 2.0 * abs(move_dist - eff_t) / max_r) * 3.0

            score += rng.random() * 0.2
            if best_pos is None or score > best_pos[0]:
                best_pos = (score, frm, to)

    return (best_cap, best_pos)


# ── Process pool (created once per process, reused across turns) ───────────────
_pool = None

def _get_pool():
    global _pool
    if _pool is None:
        try:
            ctx  = multiprocessing.get_context('spawn')
            _pool = ctx.Pool(N_WORKERS)
            print(f'[8d-py] Parallel pool: {N_WORKERS} workers ready', flush=True)
        except Exception as exc:
            print(f'[8d-py] Pool init failed ({exc}) — serial fallback', flush=True)
            _pool = False   # sentinel: don't retry
    return _pool if _pool else None

# ── Piece ─────────────────────────────────────────────────────────────────────

class Piece:
    __slots__ = ['type','pid','coords','dir','orig_pid','element','frozen_until_turn','piece_id']
    def __init__(self, t, pid, coords, dir_=None, element=None, piece_id=0):
        self.type     = t
        self.pid      = pid
        self.coords   = list(coords)
        self.dir      = dir_          # pawn direction vector or None
        self.orig_pid = pid
        # Elemental modifier (None | 'fire' | 'ice' | 'earth' | 'air'), layered on top of
        # `type` rather than encoded into it -- `type` strings already use a trailing-digit
        # convention for ranged pieces ('R7') that an element suffix would collide with.
        self.element           = element
        self.frozen_until_turn = 0    # turn_number below which this piece has zero legal moves (Ice Knight freeze)
        self.piece_id          = piece_id   # stable id used to find/clear this piece's own trail on its next move

def ckey(c): return tuple(c)

ELEMENTS = ('fire', 'ice', 'earth', 'air')

def _split_element(raw_type):
    """'R7:fire' -> ('R7','fire'); 'R7' -> ('R7', None). Colon never appears in a
    plain type code today, so this is fully backward-compatible with existing genomes."""
    if isinstance(raw_type, str) and ':' in raw_type:
        base, _, elem = raw_type.partition(':')
        return base, (elem if elem in ELEMENTS else None)
    return raw_type, None

# ── Game ──────────────────────────────────────────────────────────────────────

class Game:
    def __init__(self, dims, num_players, game_id, enforce_turns=False, skeleton=False):
        """skeleton=True builds a game with all runtime state initialised but
        NO board and no army log entry — used by /resume_game, which restores
        the board from a caller-supplied snapshot instead of generating one.
        It exists so resumed games can never again be missing an attribute:
        the previous approach (Game.__new__ + hand-listing ~10 fields) silently
        omitted elim_order, alliances, cain_points, last_capture_turn and
        player_tokens, so any resumed game crashed the moment attrition,
        diplomacy, /stats or a token check touched it."""
        self.dims        = min(max(dims, 2), NDIM)
        self.num_players = min(max(num_players, 2), 2**(NDIM-1))
        self.game_id     = game_id
        # Server-side turn scheduling. OFF by default because the existing
        # local/single-player flow and the evolution runner both drive the
        # turn order themselves (visualizer.html's gameLoop walks pids, and
        # /run_turns cycles them internally) — forcing it on would break both.
        # Competitive/online games pass enforce_turns=true at /new_game so the
        # server, not the client, owns whose turn it is.
        self.enforce_turns    = bool(enforce_turns)
        self.current_turn_pid = 0
        # Seats a human controls. Only meaningful in enforce_turns games, where
        # it stops an opponent from driving YOUR seat via /apply_ai_turn (which
        # is otherwise unauthenticated by necessity — the client legitimately
        # needs to advance bot turns).
        self.human_pids = set()
        self.turn_number = 0
        self.last_capture_turn = 0   # turn_number of the most recent capture (attrition trigger)
        self.alive       = [True] * self.num_players
        self.elim_order  = {}   # pid → turn_number when eliminated (lower = died earlier)
        self.board       = {}    # ckey → Piece
        self.move_log    = []    # compact move records for /moves endpoint
        self.last_player = 0
        self.lock        = threading.RLock()   # serialise concurrent AI/apply calls
        self.army_compositions    = {}   # pid → back_rank list
        self.player_personalities = {}   # pid → personality name
        self.army_types           = {}   # pid → 'classic'|'qnqk'
        self.kill_counts          = {}   # pid → number of captures made
        self.king_kill_counts     = {}   # pid → number of kings captured
        self.king_kill_victims    = {}   # pid → [victim_pid, ...] list of kings taken
        # pid → [piece types] this player actually held at the moment their own
        # king was captured -- i.e. their full army INCLUDING anything they'd
        # assimilated from earlier king kills of their own, captured before
        # those pieces transfer away to their killer below. Once a player is
        # dead, g.board no longer has any pieces under their pid (everything
        # cascades to the killer), so this is the only place a dead player's
        # accumulated army is still visible -- see /stats death_army_snapshot.
        self.death_army_snapshot  = {}
        # Elemental piece-type state (Fire/Ice/Earth/Air, all opt-in via a 'TYPE:element'
        # suffix on a genome's piece codes -- see _split_element). Everything below stays
        # empty/inert for any game that doesn't use element-tagged pieces.
        self._piece_id_seq  = 0
        self.trails         = {}   # ckey -> {'kind':'fire'|'ice', 'owner_piece_id':int, 'owner_pid':int, ...expiry}
        self._piece_trails  = {}   # piece_id -> set(ckey) currently marked by that piece's own trail
        self.alliances            = {}   # frozenset({a,b}) → {'turn': int, 'gains': {a:int,b:int}}
        self.alliance_cooldown    = {}   # frozenset({a,b}) → turn_number before they can re-ally
        self.cain_points          = {}   # pid → count of times this pid betrayed a pact
        # Cache for "alive pids that still own pieces" — see _apply. Invalidated
        # by anything that removes a piece or changes its owner.
        self._alive_set_cache = None
        self._alive_set_dirty = True
        # Per-seat secret, handed back once by /new_game and required on every
        # /apply_move for that pid — the only thing standing between "anyone
        # who knows the game_id" and "anyone who knows the game_id can move
        # anyone's pieces" once this engine is reachable off localhost.
        self.player_tokens = {p: secrets.token_urlsafe(16) for p in range(self.num_players)}
        # Genome mode: optional per-player piece genomes
        self.player_genomes = {}  # pid → genome dict or empty
        if ENGINE_CONFIG.get('genome_mode'):
            cfg_genomes = ENGINE_CONFIG.get('player_genomes', {})
            for _p in range(self.num_players):
                pid_s = str(_p)
                if pid_s in cfg_genomes:
                    self.player_genomes[_p] = cfg_genomes[pid_s]
                else:
                    self.player_genomes[_p] = _random_genome()
        if not skeleton:
            self._setup()
            self._log_armies()

    # ── Corner / home ──────────────────────────────────────────────────────────

    def _next_piece_id(self):
        self._piece_id_seq += 1
        return self._piece_id_seq

    def _home(self, pid):
        """Home corner for player pid: dim0=0, dim i = (pid >> (i-1))&1 * 7."""
        c = [0] * NDIM
        for i in range(1, self.dims):
            c[i] = 7 if (pid >> (i - 1)) & 1 else 0
        return c

    # ── Setup ─────────────────────────────────────────────────────────────────

    def _random_back_rank(self):
        """Random back rank: king at a random position, remaining 7 squares
        each independently drawn from Q / N / B / R."""
        rank = [random.choice(RAND_PIECES) for _ in range(BSIZE)]
        rank[random.randint(0, BSIZE - 1)] = 'K'
        return rank

    def _preset_back_rank(self, pid):
        """Armies split 50/50 — classic RNBQKBNR vs heavy-queen QNQKQQNQ.
           pid%2==0 → classic RNBQKBNR
           pid%2==1 → QNQKQQNQ  (R→Q, B→Q, one side each)"""
        if pid % 2 == 0:
            return ['R','N','B','Q','K','B','N','R']
        else:
            return ['Q','N','Q','K','Q','Q','N','Q']

    def _log_armies(self):
        """Append this game's army compositions to the persistent JSONL log."""
        entry = {
            'game_id':   self.game_id,
            'timestamp': int(time.time() * 1000),
            'armies':    {f'P{pid+1}': rank
                          for pid, rank in self.army_compositions.items()},
        }
        try:
            with open(ARMY_LOG_PATH, 'a', encoding='utf-8') as fh:
                fh.write(json.dumps(entry) + '\n')
        except Exception as e:
            print(f'[8d-py] army_log write failed: {e}', flush=True)

    def _setup(self):
        for pid in range(self.num_players):
            home = self._home(pid)

            # Army type drives personality gene pool
            army_type = 'classic' if pid % 2 == 0 else 'qnqk'
            self.army_types[pid]  = army_type
            self.kill_counts[pid]      = 0
            self.king_kill_counts[pid] = 0
            self.king_kill_victims[pid] = []

            # Genome-based or cycle-based personality.
            # Genome personality is a trait dict {cap,hunt,guard,bold};
            # cycle-based personality is a named preset string.
            genome = self.player_genomes.get(pid)
            if genome and 'personality' in genome:
                pname = genome['personality']   # may be trait dict or legacy string
            elif ENGINE_CONFIG.get('personalities_enabled', True):
                cycle = ENGINE_CONFIG.get(f'{army_type}_pers_cycle', PERSONALITY_CYCLE)
                pname = cycle[pid % len(cycle)]
            else:
                pname = 'balanced'
            self.player_personalities[pid] = pname

            # Genome-based or preset back rank
            if genome and 'pieces' in genome:
                back_rank = list(genome['pieces'])
            else:
                back_rank = self._preset_back_rank(pid)
            self.army_compositions[pid] = back_rank

            for x in range(BSIZE):
                c    = home[:]
                c[0] = x
                k    = ckey(c)
                ptype, element = _split_element(back_rank[x])
                self.board[k] = Piece(ptype, pid, c, element=element, piece_id=self._next_piece_id())

            # Pawns: one row in front of back rank toward each unique opponent
            seen_dirs = set()
            for opp in range(self.num_players):
                if opp == pid:
                    continue
                opp_home = self._home(opp)
                # Direction vector: 0 in dim 0, sign of diff in dims 1+
                dir_ = [0] * NDIM
                for a in range(1, self.dims):
                    d = opp_home[a] - home[a]
                    dir_[a] = 1 if d > 0 else (-1 if d < 0 else 0)
                if all(dir_[a] == 0 for a in range(1, self.dims)):
                    continue     # same corner, skip
                dk = tuple(dir_)
                if dk in seen_dirs:
                    continue
                seen_dirs.add(dk)
                # Place pawn row
                for x in range(BSIZE):
                    c = [home[a] + dir_[a] if a > 0 else x for a in range(NDIM)]
                    if any(c[a] < 0 or c[a] >= BSIZE for a in range(NDIM)):
                        continue
                    k = ckey(c)
                    if k not in self.board:
                        self.board[k] = Piece('P', pid, c, dir_=dir_[:], piece_id=self._next_piece_id())

    # ── Bounds check ──────────────────────────────────────────────────────────

    def _ok(self, c):
        return all(0 <= v < BSIZE for v in c)

    # ── Elemental piece types (Fire/Ice/Earth/Air) ──────────────────────────────

    def _trail_kind(self, ck):
        e = self.trails.get(ck)
        return e['kind'] if e else None

    def _clear_own_trail(self, piece):
        cks = self._piece_trails.pop(piece.piece_id, None)
        if cks:
            for ck in cks:
                self.trails.pop(ck, None)

    def _mark_trail(self, piece, path_ckeys):
        """Mark `path_ckeys` as this piece's fire/ice trail, replacing whatever
        trail it left on its previous move ("until the piece moves again")."""
        if piece.element not in ('fire', 'ice'):
            return
        self._clear_own_trail(piece)
        if piece.element == 'ice':
            entry = {'kind': 'ice', 'owner_piece_id': piece.piece_id, 'owner_pid': piece.pid,
                     'expires_at_turn': self.turn_number + 1}
        else:
            entry = {'kind': 'fire', 'owner_piece_id': piece.piece_id, 'owner_pid': piece.pid,
                     'seen_pids': set()}
        marked = set()
        for ck in path_ckeys:
            self.trails[ck] = entry   # same object for every square from this move -- they expire together
            marked.add(ck)
        if marked:
            self._piece_trails[piece.piece_id] = marked

    def _sweep_trails(self, mover_pid):
        """Called once per completed move. Ice trails expire by turn count; fire
        trails expire once every other currently-alive player has moved since they
        were laid down. Cheap no-op for any game with no elemental pieces at all."""
        if not self._piece_trails:
            return
        dead_piece_ids = []
        for pcid, cks in self._piece_trails.items():
            if not cks:
                continue
            e = self.trails.get(next(iter(cks)))   # all squares in cks share one entry object
            if not e:
                dead_piece_ids.append(pcid)
                continue
            if e['kind'] == 'ice':
                if self.turn_number >= e['expires_at_turn']:
                    dead_piece_ids.append(pcid)
            else:
                if mover_pid != e['owner_pid']:
                    e['seen_pids'].add(mover_pid)
                other_alive = {p for p in range(self.num_players) if self.alive[p] and p != e['owner_pid']}
                if other_alive and e['seen_pids'].issuperset(other_alive):
                    dead_piece_ids.append(pcid)
        for pcid in dead_piece_ids:
            cks = self._piece_trails.pop(pcid, ())
            for ck in cks:
                self.trails.pop(ck, None)

    def _line_between(self, frm, to):
        """Squares from `frm` (inclusive) up to but excluding `to`, walking in unit
        steps -- the squares a slide vacates, for fire/ice trail-marking."""
        steps = max(abs(to[i] - frm[i]) for i in range(NDIM))
        if steps == 0:
            return [ckey(frm)]
        d = [(to[i] - frm[i]) // steps for i in range(NDIM)]
        out, cur = [], list(frm)
        for _ in range(steps):
            out.append(ckey(cur))
            cur = [cur[i] + d[i] for i in range(NDIM)]
        return out

    def _is_adjacent(self, a, b):
        """Straight or diagonal neighbor (Moore neighborhood), any number of dims."""
        diffs = [a[i] - b[i] for i in range(NDIM)]
        return all(abs(d) <= 1 for d in diffs) and any(d != 0 for d in diffs)

    def _resolve_capture(self, pid, victim):
        """Shared bookkeeping for a piece being removed and credited to `pid` --
        landing on it normally, an Earth-drag collision, or a Fire/Ice Knight
        passover capture. Handles kill_counts, alliance betrayal, and full
        king-death + army-transfer if `victim` is a King. Returns the eliminated
        pid if this was a king kill, else None."""
        vk = ckey(victim.coords)
        self.board.pop(vk, None)
        self._alive_set_dirty = True
        self.kill_counts[pid] = self.kill_counts.get(pid, 0) + 1
        if victim.pid != pid and frozenset({pid, victim.pid}) in self.alliances:
            self._break_alliance(pid, victim.pid, betrayer=pid)
        if victim.type == 'K' and self.alive[victim.pid]:
            if victim.pid != pid:
                self.king_kill_counts[pid] = self.king_kill_counts.get(pid, 0) + 1
                self.king_kill_victims.setdefault(pid, []).append(victim.pid)
            self._eliminate_king_and_transfer(victim.pid, pid)
            return victim.pid
        return None

    def _eliminate_king_and_transfer(self, loser, killer_pid):
        """Eliminate `loser` and hand their remaining board pieces to `killer_pid`
        (split among killer_pid's allies) -- the shared tail of any king kill,
        however it was triggered."""
        if not self.alive[loser]:
            return
        self.alive[loser] = False
        self.elim_order[loser] = self.turn_number
        for stale_pair in [p for p in self.alliances if loser in p]:
            self.alliances.pop(stale_pair, None)
        loser_pieces = [p for p in self.board.values() if p.pid == loser]
        self.death_army_snapshot[loser] = [p.type for p in loser_pieces]
        recipients  = [killer_pid] + sorted(a for a in self._allies_of(killer_pid) if self.alive[a])
        share_count = {r: 0 for r in recipients}
        self._alive_set_dirty = True
        for i, p in enumerate(loser_pieces):
            r = recipients[i % len(recipients)]
            p.pid = r
            share_count[r] += 1
        for a in recipients[1:]:
            pair = frozenset({killer_pid, a})
            rec  = self.alliances.get(pair)
            if not rec:
                continue
            rec['gains'][killer_pid] = rec['gains'].get(killer_pid, 0) + share_count.get(killer_pid, 0)
            rec['gains'][a]          = rec['gains'].get(a, 0)          + share_count.get(a, 0)
            if abs(rec['gains'][killer_pid] - rec['gains'][a]) >= ALLIANCE_GAIN_IMBALANCE_LIMIT:
                self._break_alliance(killer_pid, a)

    def _eliminate_king_no_transfer(self, loser):
        """Environmental king death (Fire instant-kill; mirrors _attrition_tick's
        wipe) -- eliminate `loser`, snapshot their army, remove the rest of their
        pieces. No killer, no transfer."""
        if not self.alive[loser]:
            return
        self.alive[loser] = False
        self.elim_order[loser] = self.turn_number
        for stale_pair in [p for p in self.alliances if loser in p]:
            self.alliances.pop(stale_pair, None)
        self.death_army_snapshot[loser] = [p.type for p in self.board.values() if p.pid == loser]
        for ck, p in list(self.board.items()):
            if p.pid == loser:
                self.board.pop(ck, None)
        self._alive_set_dirty = True

    def _finish_move(self, mover_pid):
        """Shared tail of every completed move (including a Fire-death, which
        skips the normal placement logic but still ends the turn normally)."""
        self._advance_turn()
        self._sweep_trails(mover_pid)
        if self._alive_set_dirty or self._alive_set_cache is None:
            self._alive_set_cache = set(p.pid for p in list(self.board.values()) if self.alive[p.pid])
            self._alive_set_dirty = False
        alive_with_pieces = self._alive_set_cache
        game_over = len(alive_with_pieces) <= 1
        winner    = next(iter(alive_with_pieces)) if game_over and alive_with_pieces else None
        return game_over, winner

    def _validate_drag(self, piece, frm, to, drag):
        if piece.element != 'earth':
            return 'only Earth-type pieces can drag'
        if len(drag) > 2:
            return 'earth drag: at most 2 squares'
        delta = [to[i] - frm[i] for i in range(NDIM)]
        seen_src, seen_dest = set(), set()
        for dc in drag:
            if not self._ok(dc):
                return 'earth drag: coordinates out of bounds'
            dck = ckey(dc)
            if dck in seen_src:
                return 'earth drag: duplicate square'
            seen_src.add(dck)
            if not self._is_adjacent(frm, dc):
                return 'earth drag: square is not adjacent to the mover'
            dest = [dc[i] + delta[i] for i in range(NDIM)]
            if not self._ok(dest):
                return 'earth drag: dragged piece would leave the board'
            destk = ckey(dest)
            if destk == ckey(to) or destk in seen_dest:
                return 'earth drag: dragged pieces would collide'
            seen_dest.add(destk)
        return None

    SLIDER_BASE_TYPES = {'R', 'B', 'Q', 'NR', 'ZR', 'SNR', 'SZR', 'CAR', 'GIR', 'LKR', 'ANR'}

    def _is_slider_type(self, ptype):
        base = ptype[0] if (len(ptype) > 1 and ptype[1:].isdigit()) else ptype
        return base in self.SLIDER_BASE_TYPES

    # ── Move generation — exact replica of getLegal() ─────────────────────────

    def get_legal(self, coords):
        """Return list of (from_coords, to_coords, target_piece_or_None)."""
        k = ckey(coords)
        piece = self.board.get(k)
        if not piece:
            return []
        if piece.frozen_until_turn > self.turn_number:
            return []   # Ice Knight passover victim -- no legal moves while frozen

        pid   = piece.pid
        ptype = piece.type
        na    = self.dims
        moves = []

        # Parse compound types: 'R3' → base='R', max_range=3
        if len(ptype) > 1 and ptype[1:].isdigit():
            base_ptype = ptype[0]
            max_range  = int(ptype[1:])
        else:
            base_ptype = ptype
            max_range  = BSIZE

        def at(c):
            if not self._ok(c): return None
            return self.board.get(ckey(c))

        def add(c):
            if not self._ok(c): return
            t = at(c)
            if t and t.pid == pid: return
            moves.append((list(coords), list(c), t))

        def slide_n(d, n):
            """Slide up to n steps in direction d.

            Air-element pieces get one free hop over the first blocker they meet
            (friendly or enemy, no capture) and keep sliding -- a real stop/capture
            only happens at a *second* occupied square.

            Ice-element trails are not blockers, but a non-ice piece can't come to
            rest on one either ("slip to the other side"): those squares are simply
            never added as a stopping point, while the slide keeps walking through
            them as if they weren't there. If the slide then runs out of board (or
            hits a blocker) while still inside an unresolved ice run, there's
            nowhere left to slip to, so the last ice square becomes the forced stop.
            """
            cur = list(coords)
            allow_jump = (piece.element == 'air')
            jumped = False
            last_ice_square = None
            for _ in range(n):
                cur = [cur[i] + d[i] for i in range(NDIM)]
                if not self._ok(cur): break
                t = at(cur)
                if t:
                    if allow_jump and not jumped:
                        jumped = True
                        continue
                    if t.pid != pid:
                        moves.append((list(coords), list(cur), t))
                    break
                cck = ckey(cur)
                if self._trail_kind(cck) == 'ice' and piece.element != 'ice':
                    last_ice_square = list(cur)
                    continue
                last_ice_square = None
                moves.append((list(coords), list(cur), None))
            if last_ice_square is not None:
                moves.append((list(coords), last_ice_square, None))

        def slide(d):
            slide_n(d, BSIZE)

        if base_ptype in ('R', 'B', 'Q'):
            # Orthogonal slides (rook / queen)
            if base_ptype in ('R', 'Q'):
                for a in range(na):
                    for s in (1, -1):
                        d = [0] * NDIM; d[a] = s
                        slide_n(d, max_range)

            # Diagonal slides (bishop / queen) — capped at MAX_DIAG_PAIRS
            if base_ptype in ('B', 'Q'):
                pairs = 0
                for a in range(na):
                    if pairs >= MAX_DIAG_PAIRS: break
                    for b in range(a + 1, na):
                        if pairs >= MAX_DIAG_PAIRS: break
                        pairs += 1
                        for sa in (1, -1):
                            for sb in (1, -1):
                                d = [0] * NDIM; d[a] = sa; d[b] = sb
                                slide_n(d, max_range)

            # Filter by piece type
            if base_ptype == 'R':
                moves[:] = [(f,t,cap) for f,t,cap in moves
                            if sum(1 for i in range(NDIM) if t[i] != f[i]) == 1]
            elif base_ptype == 'B':
                moves[:] = [(f,t,cap) for f,t,cap in moves
                            if sum(1 for i in range(NDIM) if t[i] != f[i]) >= 2]

        elif ptype == 'N':
            for a in range(na):
                for b in range(na):
                    if a == b: continue
                    for la in (2, -2):
                        for lb in (1, -1):
                            c = list(coords)
                            c[a] += la; c[b] += lb
                            add(c)

        elif ptype == 'Z':
            # Zebra: jumps exactly (2,3) displacement in any axis pair (pure jumper)
            for a in range(na):
                for b in range(na):
                    if a == b: continue
                    for la in (2, -2):
                        for lb in (3, -3):
                            c = list(coords)
                            c[a] += la; c[b] += lb
                            add(c)

        elif ptype == 'NR':
            # Knightrider: slides in repeated knight-step (2,1) directions, blockable
            for a in range(na):
                for b in range(na):
                    if a == b: continue
                    for da in (2, -2):
                        for db in (1, -1):
                            d = [0] * NDIM; d[a] = da; d[b] = db
                            slide(d)

        elif ptype == 'ZR':
            # Zebrarider: slides in repeated zebra-step (2,3) directions, blockable
            for a in range(na):
                for b in range(na):
                    if a == b: continue
                    for da in (2, -2):
                        for db in (3, -3):
                            d = [0] * NDIM; d[a] = da; d[b] = db
                            slide(d)

        elif ptype == 'SN':
            # SuperKnight: pure (3,4) jumper
            for a in range(na):
                for b in range(na):
                    if a == b: continue
                    for la in (3, -3):
                        for lb in (4, -4):
                            c = list(coords)
                            c[a] += la; c[b] += lb
                            add(c)

        elif ptype == 'SNR':
            # SuperKnightRider: slides in repeated (3,4) steps, blockable
            for a in range(na):
                for b in range(na):
                    if a == b: continue
                    for da in (3, -3):
                        for db in (4, -4):
                            d = [0] * NDIM; d[a] = da; d[b] = db
                            slide(d)

        elif ptype == 'SZ':
            # SuperZebra: pure (4,5) jumper
            for a in range(na):
                for b in range(na):
                    if a == b: continue
                    for la in (4, -4):
                        for lb in (5, -5):
                            c = list(coords)
                            c[a] += la; c[b] += lb
                            add(c)

        elif ptype == 'SZR':
            # SuperZebraRider: slides in repeated (4,5) steps, blockable
            for a in range(na):
                for b in range(na):
                    if a == b: continue
                    for da in (4, -4):
                        for db in (5, -5):
                            d = [0] * NDIM; d[a] = da; d[b] = db
                            slide(d)

        # ── New horse variants ────────────────────────────────────────────────

        elif ptype == 'CA':
            # Camel: pure (3,1) leaper
            for a in range(na):
                for b in range(na):
                    if a == b: continue
                    for la in (3, -3):
                        for lb in (1, -1):
                            c = list(coords); c[a] += la; c[b] += lb; add(c)

        elif ptype == 'GI':
            # Giraffe: pure (4,1) leaper
            for a in range(na):
                for b in range(na):
                    if a == b: continue
                    for la in (4, -4):
                        for lb in (1, -1):
                            c = list(coords); c[a] += la; c[b] += lb; add(c)

        elif ptype == 'LK':
            # Longknight: pure (3,2) leaper
            for a in range(na):
                for b in range(na):
                    if a == b: continue
                    for la in (3, -3):
                        for lb in (2, -2):
                            c = list(coords); c[a] += la; c[b] += lb; add(c)

        elif ptype == 'AN':
            # Antelope: pure (4,3) leaper
            for a in range(na):
                for b in range(na):
                    if a == b: continue
                    for la in (4, -4):
                        for lb in (3, -3):
                            c = list(coords); c[a] += la; c[b] += lb; add(c)

        elif ptype == 'HA':
            # Hawk: pure (5,2) leaper
            for a in range(na):
                for b in range(na):
                    if a == b: continue
                    for la in (5, -5):
                        for lb in (2, -2):
                            c = list(coords); c[a] += la; c[b] += lb; add(c)

        elif ptype == 'CR':
            # Crane: pure (5,3) leaper
            for a in range(na):
                for b in range(na):
                    if a == b: continue
                    for la in (5, -5):
                        for lb in (3, -3):
                            c = list(coords); c[a] += la; c[b] += lb; add(c)

        elif ptype == 'DG':
            # Dragon: pure (5,4) leaper
            for a in range(na):
                for b in range(na):
                    if a == b: continue
                    for la in (5, -5):
                        for lb in (4, -4):
                            c = list(coords); c[a] += la; c[b] += lb; add(c)

        elif ptype == 'MO':
            # Moa: pure (6,1) leaper
            for a in range(na):
                for b in range(na):
                    if a == b: continue
                    for la in (6, -6):
                        for lb in (1, -1):
                            c = list(coords); c[a] += la; c[b] += lb; add(c)

        elif ptype == 'CAR':
            # Camelrider: slides in repeated (3,1) steps, blockable
            for a in range(na):
                for b in range(na):
                    if a == b: continue
                    for da in (3, -3):
                        for db in (1, -1):
                            d = [0] * NDIM; d[a] = da; d[b] = db; slide(d)

        elif ptype == 'GIR':
            # Girafferider: slides in repeated (4,1) steps, blockable
            for a in range(na):
                for b in range(na):
                    if a == b: continue
                    for da in (4, -4):
                        for db in (1, -1):
                            d = [0] * NDIM; d[a] = da; d[b] = db; slide(d)

        elif ptype == 'LKR':
            # Longknightrider: slides in repeated (3,2) steps, blockable
            for a in range(na):
                for b in range(na):
                    if a == b: continue
                    for da in (3, -3):
                        for db in (2, -2):
                            d = [0] * NDIM; d[a] = da; d[b] = db; slide(d)

        elif ptype == 'ANR':
            # Anteloperider: slides in repeated (4,3) steps, blockable
            for a in range(na):
                for b in range(na):
                    if a == b: continue
                    for da in (4, -4):
                        for db in (3, -3):
                            d = [0] * NDIM; d[a] = da; d[b] = db; slide(d)

        elif ptype == 'TR1':
            # Tripper: pure (2,1,1) 3D leaper — moves 2 in one dim, 1 in two others
            for a in range(na):
                for b in range(na):
                    if b == a: continue
                    for c in range(na):
                        if c == a or c == b: continue
                        for la in (2, -2):
                            for lb in (1, -1):
                                for lc in (1, -1):
                                    p = list(coords)
                                    p[a] += la; p[b] += lb; p[c] += lc; add(p)

        elif ptype == 'TR2':
            # Trilobite: pure (2,2,1) 3D leaper
            for a in range(na):
                for b in range(na):
                    if b == a: continue
                    for c in range(na):
                        if c == a or c == b: continue
                        for la in (2, -2):
                            for lb in (2, -2):
                                for lc in (1, -1):
                                    p = list(coords)
                                    p[a] += la; p[b] += lb; p[c] += lc; add(p)

        elif ptype == 'TR3':
            # Trebuchet: pure (3,2,1) 3D leaper
            for a in range(na):
                for b in range(na):
                    if b == a: continue
                    for c in range(na):
                        if c == a or c == b: continue
                        for la in (3, -3):
                            for lb in (2, -2):
                                for lc in (1, -1):
                                    p = list(coords)
                                    p[a] += la; p[b] += lb; p[c] += lc; add(p)

        elif ptype == 'TR4':
            # Trilby: pure (3,1,1) 3D leaper
            for a in range(na):
                for b in range(na):
                    if b == a: continue
                    for c in range(na):
                        if c == a or c == b: continue
                        for la in (3, -3):
                            for lb in (1, -1):
                                for lc in (1, -1):
                                    p = list(coords)
                                    p[a] += la; p[b] += lb; p[c] += lc; add(p)

        elif ptype == 'S':
            # Super Knight: variable-length L-shape, jumps at most ONE piece.
            # Path = axis-a1 leg first, then axis-a2 leg.
            # Count pieces on the path (excluding destination); allow move iff count <= 1.

            def _s_path_clear(delta1, a1, delta2, a2):
                """Return True if at most 1 piece lies on the L-path
                from coords to destination (destination excluded)."""
                s1 = 1 if delta1 > 0 else -1
                d1 = abs(delta1)
                count = 0
                # First leg: walk along a1 from source
                pos = list(coords)
                for step in range(1, d1 + 1):
                    pos[a1] = coords[a1] + step * s1
                    is_corner = (step == d1)
                    is_dest   = (is_corner and delta2 == 0)
                    if not is_dest and ckey(pos) in self.board:
                        count += 1
                        if count > 1: return False
                if delta2 != 0:
                    s2 = 1 if delta2 > 0 else -1
                    d2 = abs(delta2)
                    corner = list(coords); corner[a1] = coords[a1] + delta1
                    # Second leg: walk along a2 from corner, exclude destination
                    for step in range(1, d2):
                        mid = list(corner); mid[a2] = corner[a2] + step * s2
                        if ckey(mid) in self.board:
                            count += 1
                            if count > 1: return False
                return True

            # Single-axis leaps (jumping rook — vaults at most 1 piece)
            for a in range(na):
                for s in (1, -1):
                    for d in range(1, BSIZE):
                        c = list(coords); c[a] = coords[a] + d * s
                        if not self._ok(c): break
                        if _s_path_clear(d * s, a, 0, 0):
                            add(c)
            # Two-axis L-shape leaps
            for a1 in range(na):
                for a2 in range(a1 + 1, na):
                    for d1 in range(1, BSIZE):
                        for d2 in range(1, BSIZE):
                            for s1 in (1, -1):
                                for s2 in (1, -1):
                                    c = list(coords)
                                    c[a1] = coords[a1] + d1 * s1
                                    c[a2] = coords[a2] + d2 * s2
                                    if not self._ok(c): continue
                                    if _s_path_clear(d1*s1, a1, d2*s2, a2):
                                        add(c)

        elif ptype == 'K':
            # King: axial + diagonal moves (capped at MAX_K_PAIRS).
            for a in range(na):
                for s in (-1, 1):
                    c = list(coords); c[a] += s
                    add(c)
            # Diagonal moves — capped at MAX_K_PAIRS
            pairs = 0
            for a in range(na):
                if pairs >= MAX_K_PAIRS: break
                for b in range(a + 1, na):
                    if pairs >= MAX_K_PAIRS: break
                    pairs += 1
                    for sa in (-1, 1):
                        for sb in (-1, 1):
                            c = list(coords)
                            c[a] += sa; c[b] += sb
                            add(c)

        elif ptype == 'P':
            dir_ = piece.dir
            if not dir_:
                return []
            # Forward move
            fwd = [coords[i] + dir_[i] for i in range(NDIM)]
            if self._ok(fwd) and not at(fwd):
                moves.append((list(coords), fwd[:], None))
                # Double push from start row
                start_c = [self._home(piece.orig_pid)[a] + dir_[a] if a > 0 else coords[0]
                            for a in range(NDIM)]
                if ckey(coords) == ckey(start_c):
                    dbl = [fwd[i] + dir_[i] for i in range(NDIM)]
                    if self._ok(dbl) and not at(dbl):
                        moves.append((list(coords), dbl[:], None))
            # Diagonal captures — perpendicular to dir
            for a in range(na):
                if dir_[a]: continue   # skip the forward axis
                for s in (-1, 1):
                    cc = [fwd[i] + (s if i == a else 0) for i in range(NDIM)]
                    if not self._ok(cc): continue
                    t = at(cc)
                    if t and t.pid != pid:
                        moves.append((list(coords), cc[:], t))

        return moves

    # ── AI ────────────────────────────────────────────────────────────────────

    def ai_turn_allowed(self, pid):
        """Whether an untrusted caller may drive the AI for `pid`.

        Unrestricted in ordinary games (local play and the evolution runner
        both depend on driving arbitrary pids). In an enforce_turns match the
        caller may only advance a BOT seat, and only when it is genuinely that
        seat's turn — otherwise an opponent could run your seat for you, or
        spin the bot rotation forward while you are still thinking.
        Returns (True, None) or (False, reason)."""
        if not self.enforce_turns:
            return True, None
        if pid in self.human_pids:
            return False, 'that seat is human-controlled'
        if pid != self.current_turn_pid:
            return False, f'not that player\'s turn (waiting on P{self.current_turn_pid})'
        return True, None

    def ai_turn(self, pid):
        """
        Parallel committee AI  —  v3.1
        ================================
        1. Generate candidate moves (weighted piece selection).
        2. Build enemy clusters + enemy king coords for smarter targeting.
        3. Fan out to workers: each scores moves against its enemy cluster,
           with king-targeting and king-safety bonuses.
        4. Chooser: captures beat positional; king captures always win;
           among positional prefer king-approach moves.
        """
        with self.lock:
            result = self._ai_turn_locked(pid)
            # A pass (no legal move, fully-protected board, eliminated mid-turn)
            # still has to yield the turn in an enforced game, or the rotation
            # stalls on a player who can never act. _apply already advanced it
            # on the success path.
            if result is None and self.enforce_turns and pid == self.current_turn_pid:
                self._advance_turn()
            return result

    def _ai_turn_locked(self, pid):
        if not self.alive[pid]:
            return None

        self._attrition_tick()
        if not self.alive[pid]:
            return None

        my_pieces = [p for p in self.board.values() if p.pid == pid]
        if not my_pieces:
            self.alive[pid] = False
            return None

        # ── Step 1: generate candidate moves (main process, weighted) ─────────
        weights = [_psel(p.type) for p in my_pieces]
        total_w = sum(weights)
        # Fewer candidate pieces in high-D: move generation is exponentially
        # larger (Queens generate ~576 moves in 6D vs ~56 in 3D).
        MAX_PIECES = min(len(my_pieces), 6 if self.dims >= 6 else 15 if self.dims == 5 else 30)
        MAX_CANDS  = 120 if self.dims >= 6 else 300 if self.dims == 5 else 9999

        moves_data = []   # (frm, to, ttype|None, tpid|None, mover_type)
        seen_keys  = set()
        attempts   = 0

        while len(seen_keys) < MAX_PIECES and attempts < MAX_PIECES * 6:
            attempts += 1
            r = random.random() * total_w
            cumul = 0.0
            chosen = my_pieces[-1]
            for i, p in enumerate(my_pieces):
                cumul += weights[i]
                if r <= cumul:
                    chosen = p
                    break
            ck = ckey(chosen.coords)
            if ck in seen_keys:
                continue
            seen_keys.add(ck)
            for (frm, to, tgt) in self.get_legal(chosen.coords):
                moves_data.append((
                    list(frm), list(to),
                    tgt.type if tgt else None,
                    tgt.pid  if tgt else None,
                    chosen.type,
                ))
                if len(moves_data) >= MAX_CANDS:
                    break
            if len(moves_data) >= MAX_CANDS:
                break

        if not moves_data:
            # Full scan fallback — capped to avoid unbounded work in high-D
            for p in my_pieces:
                for (frm, to, tgt) in self.get_legal(p.coords):
                    moves_data.append((list(frm), list(to),
                        tgt.type if tgt else None,
                        tgt.pid  if tgt else None,
                        p.type))
                    if len(moves_data) >= MAX_CANDS:
                        break
                if len(moves_data) >= MAX_CANDS:
                    break
            if not moves_data:
                print(f'[8d-py] PASS {self.game_id} P{pid} dims={self.dims} pieces={len(my_pieces)} board={len(self.board)}', flush=True)
                return None

        # ── Diplomacy: maybe form a new alliance this turn, then respect ties ──
        self._maybe_form_alliances(pid)
        self._maybe_self_preserve(pid)
        # protected = direct allies extended outward by pid's chain_loyalty trait.
        # Direct allies alone (self._allies_of) still govern bond capacity,
        # betrayal detection, and spoils-split — see _apply().
        protected = self._protected_set(pid)
        if protected:
            # Never capture a protected player's piece — drop such moves.
            # A fully-protected network with no legal targets left is not
            # force-broken here; see _attrition_tick for how stalls resolve.
            moves_data = [m for m in moves_data if m[3] not in protected]
            if not moves_data:
                return None

        # ── Step 2: pick enemy sample + king coords for scoring ───────────────
        # ONE pass over the board builds both enemy lists. These used to be
        # three separate comprehensions (enemies, enemy kings, own king), each
        # walking all 131k pieces — four full scans per turn counting
        # my_pieces above. Append order is preserved exactly, which matters:
        # all_enemies feeds random.sample and the worker chunking, so a
        # different order would change move selection.
        MAX_ENEMIES = N_WORKERS * ENEMY_CHUNK   # 128 enemies total
        # Protected players are never hunted; when any are protected, focus fire
        # converges onto the weakest target outside the whole protected group.
        focus = self._alliance_focus(pid) if protected else None
        all_enemies = []
        enemy_kings = []
        for p in self.board.values():
            ppid = p.pid
            if ppid == pid:
                continue
            if ppid not in protected:
                all_enemies.append(p.coords)
            if p.type == 'K' and self.alive[ppid]:
                if protected:
                    if focus is not None and ppid == focus:
                        enemy_kings.append(p.coords)
                else:
                    enemy_kings.append(p.coords)
        # Our king is by definition one of my_pieces — no extra board scan.
        my_king = next((p.coords for p in my_pieces if p.type == 'K'), None)

        # ── Regicide mode: when few players remain, hunt kings exclusively ────
        alive_count = sum(1 for a in self.alive if a)
        regicide_active = (ENGINE_CONFIG.get('regicide_enabled', True) and
                           alive_count <= ENGINE_CONFIG.get('regicide_threshold', 32))
        if regicide_active:
            # Prefer king captures; otherwise filter to non-pawn pieces only
            king_caps = [(f,t,tt,tp,mt) for f,t,tt,tp,mt in moves_data if tt == 'K']
            if king_caps:
                moves_data = king_caps
            else:
                non_pawn = [(f,t,tt,tp,mt) for f,t,tt,tp,mt in moves_data if mt != 'P']
                if non_pawn:
                    moves_data = non_pawn

        # ── Build personality weights (boosted in regicide mode) ──────────────
        pname = self.player_personalities.get(pid, 'balanced')
        # pname can be a trait dict {cap,hunt,guard,bold} or a named preset string
        if isinstance(pname, dict) and 'cap' in pname:
            personality = traits_to_weights(pname)
        else:
            personality = dict(PERSONALITIES.get(pname, PERSONALITIES['balanced']))
        if regicide_active:
            personality['king_hunt']    *= 6.0   # laser-focus on kings
            personality['advance']      *= 0.3   # ignore general advancement
            personality['cap_weight']   *= 1.2   # slightly more capture-hungry

        if len(all_enemies) > MAX_ENEMIES:
            enemies = random.sample(all_enemies, MAX_ENEMIES)
        else:
            enemies = all_enemies

        # Cap enemy_kings sent to workers (enough for good targeting)
        if len(enemy_kings) > 32:
            enemy_kings = random.sample(enemy_kings, 32)

        # Build N_WORKERS chunks of ENEMY_CHUNK enemy coords each
        chunks = []
        for w in range(N_WORKERS):
            start = w * ENEMY_CHUNK
            chunks.append(enemies[start : start + ENEMY_CHUNK])

        # ── Step 3: score moves ───────────────────────────────────────────────
        tasks = [
            (moves_data, chunks[w], enemy_kings, my_king, random.randint(0, 0x7FFFFFFF), personality)
            for w in range(N_WORKERS)
        ]

        if self.dims >= 5:
            # Serial — avoids multiprocessing spawn/pickle overhead
            results = [_score_worker(t) for t in tasks]
        else:
            pool = _get_pool()
            try:
                if pool:
                    results = pool.map(_score_worker, tasks)
                else:
                    results = [_score_worker(t) for t in tasks]
            except Exception as exc:
                print(f'[8d-py] pool.map error ({exc}) — serial fallback', flush=True)
                results = [_score_worker(t) for t in tasks]

        # ── Step 4: chooser ───────────────────────────────────────────────────
        # Captures always beat positional moves.
        # Among captures: highest MVV-LVA score wins.
        # Among positional: highest advancement score wins.
        best_cap_score = None
        best_cap_move  = None
        best_pos_score = None
        best_pos_move  = None

        for (cap, pos) in results:
            if cap is not None:
                sc, frm, to, ttype, tpid = cap
                if best_cap_score is None or sc > best_cap_score:
                    best_cap_score = sc
                    best_cap_move  = (frm, to)
            if pos is not None:
                sc, frm, to = pos
                if best_pos_score is None or sc > best_pos_score:
                    best_pos_score = sc
                    best_pos_move  = (frm, to)

        chosen = best_cap_move or best_pos_move
        if not chosen:
            return None

        frm, to   = chosen
        captured  = self.board.get(ckey(to))
        # Earth pieces must actively decide their drag squares on every move --
        # no fixed default. _score_worker has no board access (it runs across a
        # multiprocessing pool for dims<5, so it can't be handed live Piece
        # objects), so this can't ride through the normal scoring tuples; it's
        # resolved here instead, right before the move that was already chosen
        # is actually applied, using the real board this Game instance holds.
        mover = self.board.get(ckey(frm))
        drag  = self.best_earth_drag(pid, frm, to) if mover and mover.element == 'earth' else None
        return self._apply(pid, frm, to, captured, drag=drag)

    def best_earth_drag(self, pid, frm, to):
        """Score the 0/1/2-square drag combinations available to an Earth move
        and return the best one. Only occupied neighbor squares are worth
        considering -- an empty square has no effect when dragged -- which keeps
        this tractable even where 'adjacent' spans thousands of cells in 8D."""
        delta = [to[i] - frm[i] for i in range(NDIM)]
        candidates = []   # (score, ckey, coords)
        for offs in itertools.product((-1, 0, 1), repeat=NDIM):
            if not any(offs):
                continue
            nb = [frm[i] + offs[i] for i in range(NDIM)]
            if not self._ok(nb):
                continue
            occ = self.board.get(ckey(nb))
            if occ is None:
                continue
            dest = [nb[i] + delta[i] for i in range(NDIM)]
            if not self._ok(dest) or ckey(dest) == ckey(to):
                continue   # would leave the board, or collide with the mover's own square
            landed_on = self.board.get(ckey(dest))
            if landed_on is not None and landed_on.pid == occ.pid:
                continue   # would land on its own side -- not a useful drag
            score = 0.0
            if landed_on is not None:
                score += max(_pval(landed_on.type), 50.0) * 10   # a bonus capture
            elif occ.pid != pid:
                score += 5.0   # relocating an enemy piece off its square has some value even with no capture
            candidates.append((score, ckey(dest), nb))
        if not candidates:
            return None
        candidates.sort(key=lambda c: -c[0])
        picks, used_dest = [], set()
        for score, destk, nb in candidates:
            if score <= 0 or len(picks) >= 2:
                break
            if destk in used_dest:
                continue   # two picks landing on the same square -- keep only the better one
            used_dest.add(destk)
            picks.append(nb)
        return picks or None

    def apply_move(self, pid, frm, to, drag=None):
        """Validate and apply a CLIENT-SUBMITTED move.

        `drag` is Earth-element-only: 0-2 coordinate pairs, each adjacent to `frm`,
        whose occupants (if any) get carried along by the same move vector -- see
        _validate_drag/_apply.

        Returns (result_dict, None) on success, (None, 'reason') on rejection.

        Every rule of the game is enforced here and nowhere else on this path:
        the client is untrusted, so anything it claims must be re-derived from
        server state. Historically this method checked only ownership and
        self-capture, which meant a client could submit ANY from→to pair — a
        rook could teleport across the board onto a king and win instantly,
        pieces could be placed off-board, and one player could move repeatedly
        without ever yielding. The AI path (_ai_turn_locked) does NOT come
        through here: it picks its move from get_legal() by construction, so
        it calls _apply directly and skips this re-validation.
        """
        with self.lock:
            if not self.alive[pid]:
                return None, 'player is eliminated'
            # Bounds FIRST — get_legal/board lookups assume in-range coords.
            if not self._ok(frm) or not self._ok(to):
                return None, 'coordinates out of bounds'
            if self.enforce_turns and pid != self.current_turn_pid:
                return None, f'not your turn (waiting on P{self.current_turn_pid})'
            fk = ckey(frm); tk = ckey(to)
            piece = self.board.get(fk)
            if not piece:
                return None, 'no piece at source square'
            if piece.pid != pid:
                return None, 'piece does not belong to you'
            captured = self.board.get(tk)
            if captured and captured.pid == pid:
                return None, 'cannot capture your own piece'
            # THE legality gate: re-derive this piece's legal destinations from
            # current board state and require `to` to be among them.
            if not any(ckey(dest) == tk for (_f, dest, _t) in self.get_legal(frm)):
                return None, 'illegal move for this piece'
            # Alliance protection applies to humans too — a player cannot
            # capture a piece belonging to someone in their protected set.
            if captured and captured.pid in self._protected_set(pid):
                return None, 'target is protected by your alliance'
            if drag:
                err = self._validate_drag(piece, frm, to, drag)
                if err:
                    return None, err
            result = self._apply(pid, frm, to, captured, drag=drag)   # advances the turn
            if result is None:
                return None, 'move could not be applied'
            return result, None

    # ── Turn scheduling (opt-in; see enforce_turns) ───────────────────────────
    def _advance_turn(self):
        """Hand the turn to the next still-alive player. No-op unless this game
        enforces turns: _apply calls this on EVERY move, and scanning up to
        num_players (128) to find the next living seat is pure overhead on the
        evolution sim's hottest path, where the runner schedules turns itself."""
        if not self.enforce_turns:
            return
        n = self.num_players
        for step in range(1, n + 1):
            nxt = (self.current_turn_pid + step) % n
            if self.alive[nxt]:
                self.current_turn_pid = nxt
                return

    def pass_turn(self, pid):
        """Yield the turn without moving. Needed only in enforced-turn games:
        a player with zero legal moves would otherwise stall the game forever.
        Verified server-side — a player cannot pass on someone else's behalf,
        and cannot pass to skip out of a losing position early since passing
        only ever advances to the next player in the normal rotation."""
        with self.lock:
            if not self.alive[pid]:
                return None, 'player is eliminated'
            if self.enforce_turns and pid != self.current_turn_pid:
                return None, f'not your turn (waiting on P{self.current_turn_pid})'
            if any(self.get_legal(p.coords)
                   for p in list(self.board.values()) if p.pid == pid):
                return None, 'you still have legal moves'
            self._advance_turn()
            return {'passed': True, 'next_player': self.current_turn_pid}, None

    def _apply(self, pid, frm, to, captured, drag=None):
        fk, tk = ckey(frm), ckey(to)
        piece = self.board.pop(fk, None)
        if not piece: return None

        # Fire instant-kill: the mover itself steps onto an active fire trail it
        # isn't immune to. Destroyed outright, no capture credited to anyone, move
        # aborted before any of the normal placement/capture logic runs. (Ice-slip
        # already redirected `to` during move generation in slide_n, so `to` here
        # is always the true final square, never mid-ice.)
        if piece.element != 'fire' and self._trail_kind(tk) == 'fire':
            if piece.type == 'K':
                self._eliminate_king_no_transfer(piece.pid)
            self.turn_number += 1
            self.last_player = pid
            self.move_log.append({'f': list(frm), 't': list(to), 'pt': piece.type,
                                   'ct': None, 'cp': None, 'pid': pid, 'fire_death': True})
            game_over, winner = self._finish_move(pid)
            return {
                'move': {'from': list(frm), 'to': list(to)},
                'piece_type': FULL_NAME.get(piece.type, piece.type),
                'captured_type': None, 'captured_pid': None, 'transferred_from': None,
                'fire_death': True,
                'player': pid, 'turn_number': self.turn_number, 'alive': self.alive[:],
                'alliances': [sorted(pair) for pair in self.alliances.keys()],
                'cain_points': {str(p): c for p, c in self.cain_points.items() if c},
                'game_over': game_over, 'winner': winner,
            }

        transferred_from = None  # pid whose pieces were transferred to `pid`
        if captured:
            transferred_from = self._resolve_capture(pid, captured)

        piece.coords = list(to)
        self.board[tk] = piece
        self.turn_number += 1
        if captured:
            self.last_capture_turn = self.turn_number
        self.last_player = pid
        self.move_log.append({
            'f':   list(frm),
            't':   list(to),
            'pt':  piece.type,
            'ct':  captured.type if captured else None,
            'cp':  captured.pid  if captured else None,
            'pid': pid,
        })

        # Earth drag: up to 2 adjacent squares (validated by _validate_drag before
        # _apply was ever called) get carried along by the same move vector.
        # Resolved simultaneously against the pre-drag board -- both occupants are
        # lifted off first, THEN placed, so e.g. A can slide into a square B is
        # simultaneously vacating.
        if drag:
            delta = [to[i] - frm[i] for i in range(NDIM)]
            drag_moves = []
            for dc in drag:
                dck = ckey(dc)
                occ = self.board.get(dck)
                if occ is None:
                    continue   # nothing there -- picking an empty square does nothing
                dest = [dc[i] + delta[i] for i in range(NDIM)]
                drag_moves.append((dck, occ, ckey(dest), dest))
            for dck, occ, destk, dest in drag_moves:
                self.board.pop(dck, None)
            for dck, occ, destk, dest in drag_moves:
                landed_on = self.board.get(destk)
                if landed_on is not None:
                    self._resolve_capture(pid, landed_on)
                occ.coords = list(dest)
                self.board[destk] = occ

        # Fire/Ice Knight passover: a Knight-type Fire/Ice piece affects whatever
        # sits on the leap's "corner near the destination" square (2 steps along
        # the long axis, 0 along the short axis, from `frm`) -- Fire captures it
        # (enemy, or same-team but not itself fire-immune), Ice freezes it for 3
        # turns instead (same eligibility, since Ice pieces are immune to freeze).
        if piece.type == 'N' and piece.element in ('fire', 'ice'):
            diffs = [(i, to[i] - frm[i]) for i in range(NDIM) if to[i] != frm[i]]
            long_axis = next((i for i, d in diffs if abs(d) == 2), None)
            if long_axis is not None:
                corner = list(frm)
                corner[long_axis] = to[long_axis]
                victim = self.board.get(ckey(corner))
                if victim is not None and not (victim.pid == piece.pid and victim.element == piece.element):
                    if piece.element == 'fire':
                        self._resolve_capture(pid, victim)
                    else:
                        victim.frozen_until_turn = self.turn_number + 3

        # Fire/Ice trail creation -- clears this piece's own previous trail first
        # ("until the piece moves again"). Slider: every square it vacated along
        # the way. Leaper: just the origin square (no meaningful "path" otherwise).
        if piece.element in ('fire', 'ice'):
            path = self._line_between(frm, to) if self._is_slider_type(piece.type) else [fk]
            self._mark_trail(piece, path)

        game_over, winner = self._finish_move(pid)

        return {
            'move':             {'from': list(frm), 'to': list(to)},
            'piece_type':       FULL_NAME.get(piece.type, piece.type),
            'captured_type':    FULL_NAME.get(captured.type, captured.type) if captured else None,
            'captured_pid':     captured.pid  if captured else None,
            'transferred_from': transferred_from,  # non-None when a king was captured
            'player':           pid,
            'turn_number':      self.turn_number,
            'alive':            self.alive[:],  # full alive snapshot for client sync
            'alliances':        [sorted(pair) for pair in self.alliances.keys()],
            'cain_points':      {str(p): c for p, c in self.cain_points.items() if c},
            'game_over':        game_over,
            'winner':           winner,
        }

    def _attrition_tick(self):
        """Called once per player-turn. If the game has gone ATTRITION_STALL_TURNS
        turns without any capture (e.g. a dense alliance network leaves no legal
        targets), every piece on the board risks dying of attrition each turn.
        A king lost this way takes its owner's whole remaining army with it —
        no transfer, the pieces just disappear. Keeps stalled games moving
        without artificially forcing alliances to split."""
        if self.turn_number - self.last_capture_turn < ATTRITION_STALL_TURNS:
            return
        for ck, piece in list(self.board.items()):
            if ck not in self.board:
                continue  # already removed earlier this tick (e.g. king wipe below)
            if random.random() >= ATTRITION_DEATH_CHANCE:
                continue
            self.board.pop(ck, None)
            self._alive_set_dirty = True
            if piece.type == 'K' and self.alive[piece.pid]:
                loser = piece.pid
                self.alive[loser] = False
                self.elim_order[loser] = self.turn_number
                for stale_pair in [p for p in self.alliances if loser in p]:
                    self.alliances.pop(stale_pair, None)
                # Snapshot before the wipe below -- same reasoning as the king-
                # capture path: this is the only place the loser's accumulated
                # army (their own + anything assimilated) is still visible.
                self.death_army_snapshot[loser] = [
                    other_p.type for other_p in self.board.values() if other_p.pid == loser
                ]
                for other_ck, other_p in list(self.board.items()):
                    if other_p.pid == loser:
                        self.board.pop(other_ck, None)

    # ── Alliances ─────────────────────────────────────────────────────────────

    def _trait_val(self, pid, name, default):
        pname = self.player_personalities.get(pid, 'balanced')
        if isinstance(pname, dict):
            return pname.get(name, default)
        return PERSONALITY_PRESETS.get(pname, PERSONALITY_PRESETS['balanced']).get(name, default)

    def _alliance_trait(self, pid):     return self._trait_val(pid, 'alliance', 4)
    def _max_bonds(self, pid):          return self._trait_val(pid, 'max_bonds', ALLIANCE_MAX_BONDS_DEFAULT)
    def _ring_pref(self, pid):          return self._trait_val(pid, 'ring_pref', ALLIANCE_RING_PREF_DEFAULT)
    def _chain_size_pref(self, pid):    return self._trait_val(pid, 'chain_size_pref', ALLIANCE_CHAIN_SIZE_PREF_DEFAULT)
    def _chain_loyalty(self, pid):      return self._trait_val(pid, 'chain_loyalty', ALLIANCE_CHAIN_LOYALTY_DEFAULT)

    def _allies_of(self, pid):
        """Direct pact partners only — governs bond capacity, betrayal, and spoils."""
        return {next(iter(pair - {pid})) for pair in self.alliances if pid in pair}

    def _component_of(self, pid):
        """Every player reachable through the alliance graph from pid, any distance
        (the whole connected chain/ring/cluster pid currently belongs to)."""
        visited, frontier = {pid}, [pid]
        while frontier:
            nxt = []
            for n in frontier:
                for nb in self._allies_of(n):
                    if nb not in visited:
                        visited.add(nb); nxt.append(nb)
            frontier = nxt
        return visited

    def _pacifism_dominant(self, pid):
        """Punnett-square gene: genome['personality']['pacifism'] is a 2-char
        genotype string ('TT','Tt','tT','tt'). Any 'T' present is dominant —
        that player is only limited by its own chain_loyalty radius (the
        ordinary, pre-gene behavior). Pure 'tt' (or missing, e.g. legacy
        genomes) is recessive and is the true pacifist phenotype: see
        _protected_set. pacifism_flip_dominant (engine config) swaps which
        allele's presence counts as dominant without touching genotype
        notation — a Tt player still shows as Tt, only which behavior it
        triggers flips."""
        pname = self.player_personalities.get(pid, 'balanced')
        if not isinstance(pname, dict):
            return True   # legacy/preset personalities: unaffected by the gene
        genotype = pname.get('pacifism', 'tt')
        has_T = 'T' in genotype
        return has_T != bool(ENGINE_CONFIG.get('pacifism_flip_dominant', False))

    def _species_of(self, pid):
        """Species id this player was bred from (stamped onto every genome by
        the runner), or None for legacy/preset personalities or genomes that
        predate species-aware breeding."""
        pname = self.player_personalities.get(pid, 'balanced')
        if isinstance(pname, dict):
            return pname.get('species')
        return None

    def _species_loyalty_dominant(self, pid):
        """Punnett-square gene: genome['personality']['species_loyalty'] is a
        2-char genotype string ('RR','Rr','rR','rr'). Any 'R' present is
        dominant — ordinary alliance behavior, species has no bearing on who
        pid will ally with or protect. Pure 'rr' is the xenophobic
        recessive: it will only form NEW direct pacts with its own species
        (see _maybe_form_alliances) and is quicker to sever an existing pact
        that exposes it to a different species (see _maybe_self_preserve).
        loyalty_flip_dominant (engine config) swaps which allele counts as
        dominant, same mechanism as pacifism_flip_dominant."""
        pname = self.player_personalities.get(pid, 'balanced')
        if not isinstance(pname, dict):
            return True   # legacy/preset personalities: unaffected by the gene
        genotype = pname.get('species_loyalty', 'RR')
        has_R = 'R' in genotype
        return has_R != bool(ENGINE_CONFIG.get('loyalty_flip_dominant', False))

    def _protected_set(self, pid):
        """Players pid will never attack/king-hunt. Pure recessive 'tt' is
        the full-pacifist phenotype: it protects its ENTIRE connected chain,
        no matter how many hops out, and can never break ranks — this is
        the cost of alliances, and the only way for a 'tt' player to regain
        any combat capability against a former ally is to actually leave the
        chain. A dominant 'T' allele instead limits protection to pid's own
        'chain_loyalty' radius (hops along the alliance graph), same as the
        pre-gene behavior. This is one-directional — protecting someone
        doesn't require them to reciprocate."""
        if not self._pacifism_dominant(pid):
            return self._component_of(pid) - {pid}
        radius = self._chain_loyalty(pid)
        if radius <= 0:
            return set()
        visited, frontier = {pid}, [pid]
        for _ in range(radius):
            nxt = []
            for n in frontier:
                for nb in self._allies_of(n):
                    if nb not in visited:
                        visited.add(nb); nxt.append(nb)
            frontier = nxt
            if not frontier:
                break
        visited.discard(pid)
        return visited

    def _form_alliance(self, a, b):
        pair = frozenset({a, b})
        self.alliances[pair] = {'turn': self.turn_number, 'gains': {a: 0, b: 0}}

    def _break_alliance(self, a, b, betrayer=None):
        pair = frozenset({a, b})
        self.alliances.pop(pair, None)
        self.alliance_cooldown[pair] = self.turn_number + ALLIANCE_COOLDOWN_TURNS
        if betrayer is not None:
            self.cain_points[betrayer] = self.cain_points.get(betrayer, 0) + 1

    def _maybe_form_alliances(self, pid):
        """AI-only diplomacy: each turn, roll a small chance to ally with another
        alive, off-cooldown player with free capacity. Chance scales with both
        players' 'alliance' trait, plus two shaping preferences:
          - ring_pref: favors densifying/closing a loop within pid's own existing
            group over reaching out to an unconnected stranger.
          - chain_size_pref: favors candidates whose resulting combined group
            lands close to pid's preferred total size (trait*2 members)."""
        my_slots = self._max_bonds(pid) - len(self._allies_of(pid))
        if my_slots <= 0:
            return
        my_trait = self._alliance_trait(pid)
        if my_trait <= 1:
            return   # lone wolves never initiate
        my_allies    = self._allies_of(pid)
        my_component = self._component_of(pid)
        my_ring_pref = self._ring_pref(pid)
        my_size_target = self._chain_size_pref(pid) * 2

        # Xenophobic ('rr') species-loyalty phenotype only initiates NEW
        # direct pacts within its own species — no bearing on existing pacts,
        # which self-preservation handles separately (see _maybe_self_preserve).
        my_species = self._species_of(pid)
        xenophobic = my_species is not None and not self._species_loyalty_dominant(pid)

        candidates = [p for p in range(self.num_players)
                      if p != pid and self.alive[p] and p not in my_allies
                      and (self._max_bonds(p) - len(self._allies_of(p))) > 0
                      and (not xenophobic or self._species_of(p) == my_species)]
        random.shuffle(candidates)
        for other in candidates:
            pair = frozenset({pid, other})
            if self.turn_number < self.alliance_cooldown.get(pair, 0):
                continue
            their_trait = self._alliance_trait(other)
            if their_trait <= 1:
                continue
            # A candidate's own betrayal history (Cain points) discounts how
            # eagerly others are willing to trust them with a new pact.
            trust = 1.0 / (1.0 + self.cain_points.get(other, 0) * CAIN_TRUST_PENALTY)

            # ring_pref: bonus for closing a loop in pid's own group, mild
            # penalty for reaching outward when pid strongly prefers rings.
            in_same_component = other in my_component
            density_factor = (my_ring_pref / 8.0) if in_same_component \
                              else 1.0 - (my_ring_pref / 8.0) * 0.5

            # chain_size_pref: how close does the merged group land to pid's target?
            other_component = self._component_of(other)
            would_be_size = len(my_component | other_component)
            size_factor = max(0.15, 1.0 - abs(would_be_size - my_size_target) / 10.0)

            chance = (my_trait/8.0) * (their_trait/8.0) * ALLIANCE_FORM_BASE_CHANCE \
                     * trust * density_factor * size_factor
            if random.random() < chance:
                self._form_alliance(pid, other)
                return   # at most one new alliance per turn

    def _maybe_self_preserve(self, pid):
        """Two independent reasons pid might prune its own network — checked
        once per turn, at most one break per turn (self-preservation, not
        betrayal — no Cain point either way):

        1. Non-reciprocal exposure: protection is one-directional
           (_protected_set) — pid guarding a chain-mate doesn't require that
           chain-mate to guard pid back. A pure 'tt' pacifist is the extreme
           case: it protects its ENTIRE chain no matter how far out, so a
           distant member outside THAT member's own chain_loyalty radius can
           legally attack pid while pid can never retaliate. With no way to
           fight back, pid's only defense is to shrink the chain it's
           exposed through.

        2. Xenophobic ('rr' species-loyalty) exposure: pid protects a chain
           that includes a member of a different species, which pid never
           wanted to be allied through in the first place — checked
           regardless of reciprocity, at a higher base chance than #1 since
           it's a standing preference, not just a defensive reaction."""
        direct = self._allies_of(pid)
        if not direct:
            return
        chain = self._protected_set(pid)
        if not chain:
            return

        unsafe = [m for m in chain if pid not in self._protected_set(m)]
        if unsafe and random.random() < SELF_PRESERVE_BREAK_CHANCE:
            self._break_alliance(pid, random.choice(list(direct)))
            return

        my_species = self._species_of(pid)
        if my_species is not None and not self._species_loyalty_dominant(pid):
            foreign = [m for m in chain if self._species_of(m) not in (None, my_species)]
            if foreign and random.random() < XENOPHOBIC_BREAK_CHANCE:
                self._break_alliance(pid, random.choice(list(direct)))

    def _alliance_focus(self, pid):
        """Weakest alive player outside pid's whole protected set (fewest pieces)
        — the shared target a protected group naturally converges on since every
        member runs this same selection rule."""
        protected = self._protected_set(pid) | {pid}
        candidates = [p for p in range(self.num_players) if self.alive[p] and p not in protected]
        if not candidates:
            return None
        counts = {p: 0 for p in candidates}
        for piece in self.board.values():
            if piece.pid in counts:
                counts[piece.pid] += 1
        return min(candidates, key=lambda p: counts.get(p, 0))

    def state_summary(self, include_pieces=False):
        s = {
            'gameId':      self.game_id,
            'players':     self.num_players,
            'dimensions':  self.dims,
            'turn_number': self.turn_number,
            'alive':       self.alive[:],
            'piece_count': len(self.board),
            'armies':        {str(pid): rank
                              for pid, rank in self.army_compositions.items()},
            'personalities': {str(pid): pname
                              for pid, pname in self.player_personalities.items()},
            'army_types':    {str(pid): atype
                              for pid, atype in self.army_types.items()},
            'alliances':     [sorted(pair) for pair in self.alliances.keys()],
            'cain_points':   {str(p): c for p, c in self.cain_points.items() if c},
        }
        if self.player_genomes:
            s['genomes'] = {str(pid): g for pid, g in self.player_genomes.items()}
        if include_pieces:
            s['pieces'] = [
                {'coords': p.coords, 'type': FULL_NAME.get(p.type, p.type), 'pid': p.pid,
                 'dir': list(p.dir) if p.type == 'P' and p.dir else None,
                 'element': p.element, 'frozen': p.frozen_until_turn > self.turn_number}
                for p in list(self.board.values())
            ]
            s['trails'] = [{'coords': list(ck), 'kind': e['kind'], 'owner_pid': e['owner_pid']}
                            for ck, e in self.trails.items()]
        return s

# ── HTTP handler ──────────────────────────────────────────────────────────────

games      = {}
games_lock = threading.Lock()

# ── Rate limiting ────────────────────────────────────────────────────────────
# Simple in-memory sliding window, keyed by (client IP, endpoint). Only bites
# once this engine is reachable off localhost — a single caller hammering
# /new_game (allocates a full game object) or /apply_ai_turn (genuinely
# CPU-expensive move scoring, especially at high dims) could otherwise tie up
# or bloat the box. Deliberately not applied to cheap read endpoints
# (/state, /stats, /dashboard, /moves) — spectators/dashboards poll those
# every few hundred ms by design, and /apply_move already requires a valid
# per-seat token so it isn't an open abuse surface the same way.
RATE_LIMITS  = {
    '/new_game':      (10, 60),    # 10 new games / 60s / IP
    '/apply_ai_turn': (240, 60),   # 240 AI-turn calls / 60s / IP (4/s)
}
_rate_buckets = {}
_rate_lock    = threading.Lock()

# ── Admin auth ───────────────────────────────────────────────────────────────
# Endpoints that mutate engine-wide state or destroy games require this secret
# once it is set. Set ENGINE_ADMIN_TOKEN in the environment for any deployment
# reachable off localhost; when it is unset (the default) these endpoints stay
# open, which keeps every existing local workflow — the evolution runner's
# /config + /end_games calls, dev tooling — working with no changes at all.
ADMIN_TOKEN = os.environ.get('ENGINE_ADMIN_TOKEN', '')

def _admin_ok(body, headers):
    if not ADMIN_TOKEN:
        return True   # not configured → local/dev mode, unrestricted
    supplied = (body or {}).get('admin_token') or headers.get('X-Admin-Token', '')
    # Constant-time compare so a caller can't recover the token byte by byte
    # from response-timing differences.
    return secrets.compare_digest(str(supplied), ADMIN_TOKEN)

def _rate_limited(ip, endpoint):
    limit = RATE_LIMITS.get(endpoint)
    if not limit:
        return False
    max_n, window = limit
    now = time.time()
    with _rate_lock:
        bucket = _rate_buckets.setdefault((ip, endpoint), [])
        cutoff = now - window
        while bucket and bucket[0] < cutoff:
            bucket.pop(0)
        if len(bucket) >= max_n:
            return True
        bucket.append(now)
        return False

class Handler(BaseHTTPRequestHandler):
    def log_message(self, *_): pass

    def _body(self):
        n = int(self.headers.get('Content-Length', 0))
        return json.loads(self.rfile.read(n)) if n else {}

    def _send(self, data, code=200):
        body = json.dumps(data).encode()
        self.send_response(code)
        self.send_header('Content-Type',   'application/json')
        self.send_header('Content-Length', len(body))
        self.send_header('Access-Control-Allow-Origin',  '*')
        self.send_header('Access-Control-Allow-Headers', 'Content-Type')
        self.end_headers()
        self.wfile.write(body)

    def do_OPTIONS(self):
        self.send_response(200)
        for h, v in [('Access-Control-Allow-Origin','*'),
                     ('Access-Control-Allow-Methods','GET,POST,OPTIONS'),
                     ('Access-Control-Allow-Headers','Content-Type')]:
            self.send_header(h, v)
        self.end_headers()

    def do_GET(self):
        ep  = self.path.split('?')[0]
        qs  = {}
        if '?' in self.path:
            for part in self.path.split('?', 1)[1].split('&'):
                if '=' in part:
                    k, v = part.split('=', 1)
                    qs[k] = v

        if ep == '/ping':
            self._send({'ok': True, 'engine': '8d-chess-py', 'version': '3.0',
                        'port': PORT, 'ndim': NDIM, 'max_players': 2**(NDIM-1),
                        'workers': N_WORKERS, 'enemy_chunk': ENEMY_CHUNK})

        elif ep == '/apply_ai_turn':
            pid = int(qs.get('player', 0))
            gid = str(qs.get('game_id', 'game1'))
            with games_lock:
                g = games.get(gid)
            if not g:
                self._send({'ok': False, 'error': 'game not found'}); return
            allowed, why = g.ai_turn_allowed(pid)
            if not allowed:
                self._send({'ok': False, 'error': why}, 403); return
            _t0 = time.time()
            result = g.ai_turn(pid)
            _dt = time.time() - _t0
            if _dt > 0.5:
                print(f'[8d-py] SLOW ai_turn {gid} P{pid} dims={g.dims} {_dt:.2f}s', flush=True)
            if result is None:
                self._send({'ok': True, 'turn': {
                    'pass': True, 'move': None,
                    'piece_type': None, 'captured_type': None}})
                return
            self._send({'ok': True, 'turn': result})

        elif ep == '/legal_moves':
            gid  = str(qs.get('game_id', 'game1'))
            frm_s = qs.get('from', '')
            with games_lock:
                g = games.get(gid)
            if not g or not frm_s:
                self._send({'ok': False, 'error': 'bad request'}); return
            try:
                frm = [int(x) for x in frm_s.split(',')]
            except Exception:
                self._send({'ok': False, 'error': 'bad from coords'}); return
            # Pad/trim to game dims
            frm = (frm + [0]*NDIM)[:NDIM]
            moves = g.get_legal(frm)
            self._send({'ok': True,
                        'moves': [list(to) for (_, to, _) in moves],
                        'count': len(moves)})

        elif ep == '/state':
            # Full board snapshot — used by client on init/reconnect so it
            # can sync to the engine's actual piece positions rather than
            # reconstructing from scratch (which would be wrong mid-game).
            gid = qs.get('game_id', 'game1')
            with games_lock:
                g = games.get(gid)
            if not g:
                self._send({'ok': False, 'error': 'game not found'}); return
            self._send({'ok': True, 'state': g.state_summary(include_pieces=True)})

        elif ep == '/moves':
            # Lightweight delta feed for the 3-D visualiser.
            # Client sends since=N (index into move_log).
            # Returns moves[N:], new index, turn number, active player.
            since = int(qs.get('since', 0))
            gid   = qs.get('game_id', 'game1')
            with games_lock:
                g = games.get(gid)
            if not g:
                self._send({'ok': False, 'error': 'game not found'}); return
            moves = g.move_log[since:]
            self._send({
                'ok':          True,
                'moves':       moves,
                'idx':         len(g.move_log),   # next since value
                'turn':        g.turn_number,
                'active':      g.last_player,
                'pieces':      len(g.board),
                'alive':       sum(g.alive),
                # Server-side capture total. The spectator cannot derive this:
                # it joins at the live edge and never replays history, so its
                # own tally starts at 0 mid-game. Every capture increments
                # exactly one player's kill_counts, so the sum is the true total.
                'captures':    sum(g.kill_counts.values()),
                'alliances':   [sorted(pair) for pair in g.alliances.keys()],
                'cain_points': {str(p): c for p, c in g.cain_points.items() if c},
            })

        elif ep == '/config':
            self._send({'ok': True, 'config': ENGINE_CONFIG})

        elif ep == '/dashboard':
            # Return a live snapshot of the most recently active game.
            # Used by evolution.html to display live gen/turn/kills/archetype data.
            def _archetype_label(t):
                if not isinstance(t, dict): return 'balanced'
                if t.get('bold', 4) >= 7 and t.get('cap', 4) >= 7:   return 'aggressive'
                if t.get('guard', 4) >= 7 and t.get('bold', 4) <= 3:  return 'defensive'
                if t.get('hunt', 4) >= 7:                              return 'positional'
                if t.get('bold', 4) >= 7:                              return 'bold'
                if t.get('revenge', 4) >= 7:                           return 'avenger'
                if t.get('bias', 4) >= 7:                              return 'sectarian'
                if t.get('bias', 4) <= 2:                              return 'tribalist'
                if t.get('alliance', 4) >= 7:                          return 'diplomat'
                return 'balanced'

            # Use the module-level TRAIT_NAMES, never a local copy: this list
            # previously held only the first 9 traits while TRAIT_NAMES had 13,
            # so the dashboard's sort_keys silently omitted ring_pref,
            # chain_size_pref, max_bonds and chain_loyalty — sorting the
            # survivor list by any of those quietly fell back to a default.
            _TRAIT_NAMES = TRAIT_NAMES

            with games_lock:
                if not games:
                    self._send({'ok': False}); return
                # Pick the most recently CREATED game (dict preserves insertion
                # order) — not "most alive players", which used to work when
                # multiple games ran truly concurrently but breaks under
                # sequential dispatch: a just-finished game sits frozen with a
                # high turn count, and once the new game's population drops to
                # or below that frozen alive count, alive/turn picks the STALE
                # finished game over the actually-live one. Games are only
                # ever created one at a time (the runner never issues the next
                # /new_game until the previous game is done), so "newest
                # inserted" always is "currently active" in both single-game
                # and parallel-sequential modes.
                g = list(games.values())[-1]
                # Copy needed fields under the lock
                gid             = g.game_id
                turn            = g.turn_number
                alive_list      = g.alive[:]
                kill_counts     = dict(g.kill_counts)
                king_kill_counts = dict(g.king_kill_counts)
                genomes         = {pid: dict(gen) for pid, gen in g.player_genomes.items()}
                num_players     = g.num_players
                alliances_list  = [sorted(pair) for pair in g.alliances.keys()]
                alliance_gains  = {'-'.join(map(str, sorted(pair))): dict(rec['gains'])
                                    for pair, rec in g.alliances.items()}
                cain_points     = {str(p): c for p, c in g.cain_points.items() if c}

            alive_count = sum(1 for a in alive_list if a)

            # Parse gen number from game_id (e.g. 'gen_d005' → 5)
            gen_num = 0
            try:
                import re as _re
                m = _re.search(r'(\d+)$', gid)
                if m: gen_num = int(m.group(1))
            except Exception: pass

            def _build_player(pid):
                g_dict     = genomes.get(pid, {})
                pieces     = g_dict.get('pieces', [])
                pers       = g_dict.get('personality', {})
                kills      = kill_counts.get(pid, 0)
                king_kills = king_kill_counts.get(pid, 0)
                non_k      = [p for p in pieces if p != 'K']
                arch       = _archetype_label(pers)
                sort_keys  = {
                    'kills':           kills,
                    'king_kills':      king_kills,
                    'total_pieces':    len(pieces),
                    'backrank_pieces': len(non_k),
                }
                for tn in _TRAIT_NAMES:
                    sort_keys[tn] = pers.get(tn, 4) if isinstance(pers, dict) else 4
                return {
                    'pid':            pid,
                    'pid_label':      f'P{pid + 1}',
                    'kills':          kills,
                    'king_kills':     king_kills,
                    'pieces':         pieces,
                    'pieces_display': ' '.join(non_k),
                    'personality':    pers,
                    'archetype':      arch,
                    'sort_keys':      sort_keys,
                }

            alive_players = [_build_player(pid)
                             for pid in range(num_players)
                             if pid < len(alive_list) and alive_list[pid]]
            dead_players  = [_build_player(pid)
                             for pid in range(num_players)
                             if pid < len(alive_list) and not alive_list[pid]]

            alive_players.sort(key=lambda x: -x['kills'])
            dead_players.sort(key=lambda x: -x['kills'])

            top_killers = []
            for p in alive_players[:3]:
                top_killers.append({
                    'pid':          p['pid'],
                    'pid_label':    p['pid_label'],
                    'kills':        p['kills'],
                    'pieces_display': p['pieces_display'],
                    'personality':  p['personality'],
                    'archetype':    p['archetype'],
                })

            self._send({
                'ok':         True,
                'gen':        gen_num,
                'game_id':    gid,
                'turn':       turn,
                'alive_count': alive_count,
                'top_killers': top_killers,
                'survivors':  alive_players,
                'dead':       dead_players,
                'alliances':      alliances_list,
                'alliance_gains': alliance_gains,
                'cain_points':    cain_points,
            })

        elif ep == '/evo/log':
            log_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'evo_log.json')
            try:
                with open(log_path, encoding='utf-8') as fh:
                    self._send({'ok': True, 'log': json.load(fh)})
            except FileNotFoundError:
                self._send({'ok': True, 'log': []})
            except Exception as e:
                self._send({'ok': False, 'error': str(e)})

        elif ep == '/stats':
            gid = qs.get('game_id', 'game1')
            with games_lock:
                g = games.get(gid)
            if not g:
                self._send({'ok': False, 'error': 'game not found'}); return
            # Build live piece list per player from current board state
            live_pieces_map = {}
            for p in list(g.board.values()):
                live_pieces_map.setdefault(str(p.pid), []).append(p.type)

            stats_payload = {
                'kills':              {str(pid): g.kill_counts.get(pid, 0)
                                       for pid in range(g.num_players)},
                'king_kills':         {str(pid): g.king_kill_counts.get(pid, 0)
                                       for pid in range(g.num_players)},
                'king_kill_victims':  {str(pid): list(vlist)
                                       for pid, vlist in g.king_kill_victims.items()
                                       if vlist},
                'alive':              g.alive[:],
                'elim_order':         {str(pid): t for pid, t in g.elim_order.items()},
                'turn':               g.turn_number,
                'army_types':         {str(pid): g.army_types.get(pid, 'classic')
                                       for pid in range(g.num_players)},
                'personalities':      {str(pid): g.player_personalities.get(pid, 'balanced')
                                       for pid in range(g.num_players)},
                'live_pieces':        live_pieces_map,
                'death_army_snapshot': {str(pid): types
                                        for pid, types in g.death_army_snapshot.items()},
                'alliances':          [sorted(pair) for pair in g.alliances.keys()],
                'alliance_gains':     {'-'.join(map(str, sorted(pair))): dict(rec['gains'])
                                       for pair, rec in g.alliances.items()},
                'cain_points':        {str(p): c for p, c in g.cain_points.items() if c},
            }
            if g.player_genomes:
                stats_payload['genomes'] = {str(pid): gen
                                            for pid, gen in g.player_genomes.items()}
            self._send({'ok': True, 'stats': stats_payload})

        else:
            self._send({'ok': False, 'error': 'not found'}, 404)

    def do_POST(self):
        try:
            # Always drain the request body first, even if the rate limit
            # check below is about to reject it — an unread body left on the
            # socket would corrupt whatever request comes next on this
            # connection.
            body = self._body()
            ep   = self.path.split('?')[0]
            if _rate_limited(self.client_address[0], ep):
                self._send({'ok': False, 'error': 'rate limited'}, 429); return

            if ep == '/ping':
                self._send({'ok': True})

            elif ep == '/new_game':
                dims     = int(body.get('dimensions', body.get('dims', 8)))
                nplayers = int(body.get('players', 2))
                gid      = str(body.get('game_id', 'game1'))
                g = Game(dims, nplayers, gid,
                         enforce_turns=bool(body.get('enforce_turns', False)))
                try:
                    g.human_pids = {int(p) for p in body.get('human_pids', [])}
                except (TypeError, ValueError):
                    self._send({'ok': False, 'error': 'human_pids must be integers'}, 400); return
                with games_lock:
                    # Refuse to clobber a live COMPETITIVE game — someone who
                    # guessed a contest game_id could otherwise wipe a match in
                    # progress just by calling /new_game on it. Deliberately
                    # scoped to enforce_turns games only: the evolution runner
                    # legitimately re-creates the same generation id when it
                    # resumes after a crash, and must keep working unchanged.
                    prev = games.get(gid)
                    if prev is not None and prev.enforce_turns:
                        self._send({'ok': False,
                                    'error': f'game_id {gid} is an active match'}, 409); return
                    games[gid] = g
                print(f'[8d-py] new_game  id={gid}  dims={g.dims}  '
                      f'players={g.num_players}  pieces={len(g.board)}  '
                      f'enforce_turns={g.enforce_turns}', flush=True)
                # Tokens are only ever handed out here, directly to whoever
                # created the game — every other endpoint that returns game
                # state (/state, /stats, /dashboard, /moves, ...) is polled
                # by spectators too and must never echo them back.
                self._send({'ok': True, 'state': g.state_summary(),
                            'tokens': {str(p): t for p, t in g.player_tokens.items()}})

            elif ep == '/apply_ai_turn':
                pid = int(body.get('player', 0))
                gid = str(body.get('game_id', 'game1'))
                with games_lock:
                    g = games.get(gid)
                if not g:
                    self._send({'ok': False, 'error': 'game not found'}); return
                allowed, why = g.ai_turn_allowed(pid)
                if not allowed:
                    self._send({'ok': False, 'error': why}, 403); return
                _t0 = time.time()
                result = g.ai_turn(pid)
                _dt = time.time() - _t0
                if _dt > 0.5:
                    print(f'[8d-py] SLOW ai_turn {gid} P{pid} dims={g.dims} {_dt:.2f}s', flush=True)
                if result is None:
                    self._send({'ok': True, 'turn': {
                        'pass': True, 'move': None,
                        'piece_type': None, 'captured_type': None}})
                    return
                self._send({'ok': True, 'turn': result})

            elif ep == '/apply_move':
                pid   = int(body.get('player', 0))
                gid   = str(body.get('game_id', 'game1'))
                token = body.get('token')
                frm = body.get('from'); to = body.get('to')
                with games_lock:
                    g = games.get(gid)
                if not g or not frm or not to:
                    self._send({'ok': False, 'error': 'bad request'}); return
                # Reject unless the caller proves they hold this specific
                # seat's secret (handed out once, by /new_game) — without
                # this, anyone who knows a game_id could move any player's
                # pieces. Local single-player/spectator paths are unaffected:
                # they never call this endpoint with a mismatched pid.
                if g.player_tokens.get(pid) != token:
                    self._send({'ok': False, 'error': 'invalid or missing token'}, 403); return
                # Pad/trim coords to NDIM so board key lookup works. Coerce to
                # int as well — a client can put anything in JSON, and a string
                # or float would otherwise reach the board dict as a key that
                # compares unequal to every real coordinate.
                try:
                    frm = [int(v) for v in (list(frm) + [0]*NDIM)[:NDIM]]
                    to  = [int(v) for v in (list(to)  + [0]*NDIM)[:NDIM]]
                    drag_raw = body.get('drag') or []
                    drag = [[int(v) for v in (list(dc) + [0]*NDIM)[:NDIM]] for dc in drag_raw]
                except (TypeError, ValueError):
                    self._send({'ok': False, 'error': 'coordinates must be integers'}, 400); return
                result, reason = g.apply_move(pid, frm, to, drag=drag or None)
                if result is None:
                    self._send({'ok': False, 'error': reason or 'illegal move'}, 400)
                else:
                    self._send({'ok': True, 'turn': result})

            elif ep == '/pass_turn':
                pid   = int(body.get('player', 0))
                gid   = str(body.get('game_id', 'game1'))
                token = body.get('token')
                with games_lock:
                    g = games.get(gid)
                if not g:
                    self._send({'ok': False, 'error': 'game not found'}); return
                if g.player_tokens.get(pid) != token:
                    self._send({'ok': False, 'error': 'invalid or missing token'}, 403); return
                result, reason = g.pass_turn(pid)
                if result is None:
                    self._send({'ok': False, 'error': reason}, 400)
                else:
                    self._send({'ok': True, **result})

            elif ep == '/config':
                # ENGINE_CONFIG is a single process-wide dict consulted by every
                # future /new_game, so an unauthenticated write here changes the
                # rules for every other user on the box.
                if not _admin_ok(body, self.headers):
                    self._send({'ok': False, 'error': 'admin token required'}, 403); return
                for k, v in body.items():
                    if k == 'admin_token':
                        continue   # never persist the credential into the config
                    ENGINE_CONFIG[k] = v   # accept any key (cycles, flags, etc.)
                print(f'[8d-py] config updated: {ENGINE_CONFIG}', flush=True)
                self._send({'ok': True, 'config': ENGINE_CONFIG})

            elif ep == '/run_turns':
                # Headless batch runner: drives N full AI turns server-side.
                # Returns when n turns are done or a single player remains.
                gid = str(body.get('game_id', 'game1'))
                n   = int(body.get('n', 128))
                with games_lock:
                    g = games.get(gid)
                if not g:
                    self._send({'ok': False, 'error': 'game not found'}); return
                turns_run = 0
                pid = (g.last_player + 1) % g.num_players
                for _ in range(n):
                    if sum(g.alive) <= 1:
                        break
                    g.ai_turn(pid)
                    turns_run += 1
                    pid = (pid + 1) % g.num_players
                self._send({'ok': True,
                            'turns_run': turns_run,
                            'alive':     sum(g.alive),
                            'turn':      g.turn_number})

            elif ep in ('/state', '/get_state', '/board'):
                gid = str(body.get('game_id', 'game1'))
                full = body.get('include_pieces', False)
                with games_lock:
                    g = games.get(gid)
                if not g:
                    self._send({'ok': False, 'error': 'game not found'}); return
                self._send({'ok': True, 'state': g.state_summary(include_pieces=full)})

            elif ep == '/game_status':
                # Return flat stats (alive list, kills, turn, etc.) for a given game.
                # Used by genetic_runner_d after run_game() finishes.
                gid = str(body.get('game_id', 'game1'))
                with games_lock:
                    g = games.get(gid)
                if not g:
                    self._send({'ok': False, 'error': 'game not found'}); return
                payload = {
                    'kills':      {str(pid): g.kill_counts.get(pid, 0)
                                   for pid in range(g.num_players)},
                    'king_kills': {str(pid): g.king_kill_counts.get(pid, 0)
                                   for pid in range(g.num_players)},
                    'alive':      g.alive[:],
                    'turn':       g.turn_number,
                    'turns':      g.turn_number,
                    'elim_order': {str(pid): t for pid, t in g.elim_order.items()},
                }
                if g.player_genomes:
                    payload['genomes'] = {str(pid): gen
                                          for pid, gen in g.player_genomes.items()}
                self._send({'ok': True, **payload})

            elif ep == '/resume_game':
                # Restore a game state so the runner can continue calling /run_turns on it.
                # Accepts: game_id, alive (list of bools), kills (dict str→int),
                #          genomes (dict str→genome), turn (int, optional).
                gid     = str(body.get('game_id', 'game1'))
                alive_b = body.get('alive', [])
                kills_d = body.get('kills', {})
                genomes_d = body.get('genomes', {})
                turn_n  = int(body.get('turn', 0))
                n_players = len(alive_b)
                if n_players < 2:
                    self._send({'ok': False, 'error': 'alive list too short'}); return

                with games_lock:
                    if gid in games:
                        g = games[gid]
                    else:
                        # skeleton=True runs the normal __init__ (so EVERY
                        # attribute exists and stays in sync as fields are
                        # added) but skips board generation, since the caller
                        # restores the board itself just below.
                        g = Game(NDIM, n_players, gid, skeleton=True)
                        games[gid] = g

                    # Restore mutable state
                    g.alive        = [bool(a) for a in alive_b]
                    g.kill_counts  = {int(k): int(v) for k, v in kills_d.items()}
                    g.turn_number  = turn_n
                    g.last_player  = 0
                    # Restore genomes (used by /dashboard)
                    g.player_genomes = {}
                    for pid_s, genome in genomes_d.items():
                        g.player_genomes[int(pid_s)] = genome

                print(f'[8d-py] resume_game  id={gid}  players={n_players}  turn={turn_n}', flush=True)
                self._send({'ok': True, 'game_id': gid, 'turn': turn_n})

            elif ep == '/end_game':
                # Release a finished game's memory. Safe to call on an
                # already-removed or unknown game_id (no-op, still ok:True).
                if not _admin_ok(body, self.headers):
                    self._send({'ok': False, 'error': 'admin token required'}, 403); return
                gid = str(body.get('game_id', 'game1'))
                with games_lock:
                    existed = games.pop(gid, None) is not None
                self._send({'ok': True, 'game_id': gid, 'removed': existed})

            elif ep == '/end_games':
                # Bulk version of /end_game — accepts a list of game_ids.
                if not _admin_ok(body, self.headers):
                    self._send({'ok': False, 'error': 'admin token required'}, 403); return
                gids = body.get('game_ids', [])
                removed = []
                with games_lock:
                    for gid in gids:
                        gid = str(gid)
                        if games.pop(gid, None) is not None:
                            removed.append(gid)
                self._send({'ok': True, 'removed': removed, 'requested': len(gids)})

            else:
                self._send({'ok': False, 'error': f'unknown: {ep}'}, 404)

        except Exception as e:
            import traceback
            traceback.print_exc()
            self._send({'ok': False, 'error': str(e)}, 500)

# ── Entry point ───────────────────────────────────────────────────────────────

if __name__ == '__main__':
    # On Windows multiprocessing requires this guard in the main module.
    multiprocessing.freeze_support()

    port = int(sys.argv[1]) if len(sys.argv) > 1 else PORT
    if len(sys.argv) > 2:
        NDIM = int(sys.argv[2])   # override NDIM for higher-dimensional engines
    # Localhost by default, same as always — only override via env var for an
    # actual public/external deployment (e.g. behind a reverse proxy), never
    # by changing this default, so a plain local run can't be exposed by
    # accident.
    bind_host = os.environ.get('ENGINE_BIND', '127.0.0.1')
    max_p = 2**(NDIM-1)
    print(f'[8d-py] {NDIM}D Chess Engine v3.0 — {bind_host}:{port}', flush=True)
    print(f'[8d-py] Board: 8^{NDIM} hypercube | {NDIM} axes | {max_p} players max', flush=True)
    print(f'[8d-py] AI: {N_WORKERS} parallel workers × {ENEMY_CHUNK} enemies each', flush=True)

    # Warm up the process pool before the first request arrives.
    _get_pool()

    class ThreadedHTTPServer(ThreadingMixIn, HTTPServer):
        daemon_threads = True   # threads die when main process exits

    server = ThreadedHTTPServer((bind_host, port), Handler)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print('[8d-py] Shutting down.', flush=True)
        if _pool:
            _pool.terminate()
