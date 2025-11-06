# =============================================================================
# CHESS GAME WITH STOCKFISH AI
# =============================================================================
# A complete chess implementation with:
# - Full FIDE rules (castling, en passant, promotion, draw conditions)
# - Stockfish AI opponent (plays as black)
# - Adjustable difficulty (Easy/Medium/Hard)
# - Smooth animations and visual feedback
# - Timer system for both players
# =============================================================================

# Imports
import pygame
import subprocess
import threading
import queue
import os
import time
import random

# =============================================================================
# ANIMATION CONFIGURATION
# =============================================================================
# Controls how pieces move smoothly across the board
animating = False  # Whether an animation is currently playing
anim_data = {}  # Stores data about the animating piece (position, type, color)
ANIMATION_SPEED = 15  # Pixels per frame - higher = faster movement

# =============================================================================
# PROMOTION STATE
# =============================================================================
# Tracks when a pawn reaches the opposite end and needs to be promoted
promotion_pending = False  # True when waiting for player to choose promotion piece
promotion_color = None  # 'white' or 'black' - which player is promoting
promotion_index = None  # Index of the pawn in the pieces list
promotion_location = None  # Board coordinates where promotion happened
promotion_choices = ['queen', 'rook', 'bishop', 'knight']  # Available promotion pieces

# =============================================================================
# DIFFICULTY SETTINGS FOR STOCKFISH AI
# =============================================================================
# Controls how strong the AI opponent is
difficulty_choice = 'M'  # Current difficulty: 'E' (Easy), 'M' (Medium), or 'H' (Hard)
# Each difficulty profile configures multiple Stockfish parameters:
# - skill: Stockfish's skill level (0-20, where 20 is strongest)
# - limit_strength: Whether to limit the engine to a specific ELO rating
# - elo: Target ELO rating (strength level - higher is stronger)
# - contempt: How much the engine values a draw vs playing for a win
# - movetime: How long the engine thinks (milliseconds)
DIFFICULTY_PROFILES = {
    'E': {  # Easy - Beginner friendly, around 800 ELO
        'skill': 0,
        'limit_strength': True,
        'elo': 800,
        'contempt': 0,
        'movetime': 60
    },
    'M': {  # Medium - Intermediate player, around 1300 ELO
        'skill': 5,
        'limit_strength': True,
        'elo': 1300,
        'contempt': 0,
        'movetime': 120
    },
    'H': {  # Hard - Advanced player, around 1800 ELO
        'skill': 12,
        'limit_strength': True,
        'elo': 1800,
        'contempt': 0,
        'movetime': 250
    }
}

# =============================================================================
# UTILITY FUNCTIONS - Chess Notation Conversion
# =============================================================================
def square_to_coords(square):
    """
    Convert chess notation to board coordinates
    Example: 'e4' -> (4, 4)
    """
    file = ord(square[0]) - ord('a')  # Convert letter to number (a=0, b=1, etc.)
    rank = 8 - int(square[1])  # Convert rank (8 at top = 0, 1 at bottom = 7)
    return (file, rank)

def coords_to_square(x, y):
    """
    Convert board coordinates to chess notation
    Example: (4, 4) -> 'e4'
    """
    file = chr(ord('a') + x)  # Convert number to letter
    rank = 8 - y  # Convert y coordinate to rank number
    return f"{file}{rank}"

# =============================================================================
# PYGAME INITIALIZATION
# =============================================================================
pygame.init()

# Screen dimensions
# Add 1 more column (100px) to the far left; increase overall WIDTH to fit
BOARD_W, BOARD_H = 800, 800  # Chess board size (8x8 squares of 100px each)
CELL = 100  # Size of each square on the board
LEFT_PANEL_WIDTH = 300  # Far-left area (was 200, now one extra column = 300)
RIGHT_PANEL_WIDTH = 200  # Right captured panel size remains 200
BOARD_X_OFFSET = LEFT_PANEL_WIDTH  # Board starts after left panel
RIGHT_UI_GUTTER = 200  # Extra UI area on the far right (history, etc.)
WIDTH, HEIGHT = LEFT_PANEL_WIDTH + BOARD_W + RIGHT_PANEL_WIDTH + RIGHT_UI_GUTTER, 900

# Create the game window
screen = pygame.display.set_mode([WIDTH, HEIGHT])
pygame.display.set_caption('AutoChess')

# Fonts for different UI elements
font = pygame.font.Font('freesansbold.ttf', 20)  # Regular text
small_font = pygame.font.Font('freesansbold.ttf', 16)  # Small text (buttons, status)
big_font = pygame.font.Font('freesansbold.ttf', 40)  # Large text (promotion dialog)

# Frame rate control
timer = pygame.time.Clock()
fps = 60  # Target frames per second

# =============================================================================
# PERFORMANCE OPTIMIZATION - Pre-rendered Background
# =============================================================================
# Instead of drawing the board squares, grid lines, and panels every frame,
# we create one static image and just blit (copy) it each frame.
# This significantly improves performance by reducing draw calls.
def build_static_bg():
    """
    Create a pre-rendered background surface with:
    - Checkerboard pattern for the chess board
    - Side panels for captured pieces
    - Grid lines
    - Bottom status panel
    """
    surf = pygame.Surface((WIDTH, HEIGHT)).convert()
    
    # Fill base background
    surf.fill(pygame.Color('dark gray'))
    
    # Draw side panels (for showing captured pieces)
    pygame.draw.rect(surf, pygame.Color('azure3'), [0, 0, LEFT_PANEL_WIDTH, BOARD_H])  # Left panel
    # In the very far-left column, "delete" top 2 and bottom 2 squares by restoring base bg
    for r in (0, 1, 6, 7):
        pygame.draw.rect(surf, pygame.Color('dark gray'), [0, r * CELL, CELL, CELL])
    pygame.draw.rect(surf, pygame.Color('snow'), [BOARD_X_OFFSET + BOARD_W, 0, RIGHT_PANEL_WIDTH, BOARD_H])  # Right panel
    # In the very far-right column, "delete" top 2 and bottom 2 squares by restoring base bg
    right_col_x = BOARD_X_OFFSET + BOARD_W + RIGHT_PANEL_WIDTH - CELL
    for r in (0, 1, 6, 7):
        pygame.draw.rect(surf, pygame.Color('dark gray'), [right_col_x, r * CELL, CELL, CELL])
    
    # Draw checkerboard pattern (32 squares in alternating pattern)
    for i in range(32):
        column = i % 4
        row = i // 4
        # Alternate colors based on row parity
        if row % 2 == 0:
            pygame.draw.rect(surf, pygame.Color('snow'), [BOARD_X_OFFSET + 600 - (column * 200), row * 100, 100, 100])
            pygame.draw.rect(surf, pygame.Color('azure3'), [BOARD_X_OFFSET + 700 - (column * 200), row * 100, 100, 100])
        else:
            pygame.draw.rect(surf, pygame.Color('snow'), [BOARD_X_OFFSET + 700 - (column * 200), row * 100, 100, 100])
            pygame.draw.rect(surf, pygame.Color('azure3'), [BOARD_X_OFFSET + 600 - (column * 200), row * 100, 100, 100])
    
    # Bottom panel for timers and buttons
    pygame.draw.rect(surf, pygame.Color('dark gray'), [0, 800, WIDTH, 100])
    
    # Draw grid lines to separate squares (left panel + board + right panel)
    total_grid_width = LEFT_PANEL_WIDTH + BOARD_W + RIGHT_PANEL_WIDTH
    total_cols = total_grid_width // CELL
    for i in range(9):  # Horizontal lines across the grid area
        pygame.draw.line(surf, pygame.Color('black'), (0, CELL * i), (total_grid_width, CELL * i), 2)
    for i in range(total_cols + 1):  # Vertical lines for each column boundary
        x = CELL * i
        pygame.draw.line(surf, pygame.Color('black'), (x, 0), (x, BOARD_H), 2)
    
    return surf

# Create the static background once at startup
static_bg = build_static_bg()

# =============================================================================
# PERFORMANCE OPTIMIZATION - Timer Text Caching
# =============================================================================
# Timer text is only re-rendered when the time value changes (once per second),
# not every frame (60 times per second). This saves rendering time.
last_white_time_str = None  # Last rendered time string for white
last_black_time_str = None  # Last rendered time string for black
cached_white_timer = None  # Cached surface with white's time
cached_black_timer = None  # Cached surface with black's time

# =============================================================================
# GAME STATE - All current game data
# =============================================================================

# Piece positions (parallel lists - index matches between pieces and locations)
# Starting position: back rank has special pieces, second rank has pawns
white_pieces = ['rook', 'knight', 'bishop', 'queen', 'king', 'bishop', 'knight', 'rook',
                'pawn', 'pawn', 'pawn', 'pawn', 'pawn', 'pawn', 'pawn', 'pawn']
white_locations = [(0, 7), (1, 7), (2, 7), (3, 7), (4, 7), (5, 7), (6, 7), (7, 7),  # Back rank
                   (0, 6), (1, 6), (2, 6), (3, 6), (4, 6), (5, 6), (6, 6), (7, 6)]  # Pawns

black_pieces = ['rook', 'knight', 'bishop', 'queen', 'king', 'bishop', 'knight', 'rook',
                'pawn', 'pawn', 'pawn', 'pawn', 'pawn', 'pawn', 'pawn', 'pawn']
black_locations = [(0, 0), (1, 0), (2, 0), (3, 0), (4, 0), (5, 0), (6, 0), (7, 0),  # Back rank
                   (0, 1), (1, 1), (2, 1), (3, 1), (4, 1), (5, 1), (6, 1), (7, 1)]  # Pawns

# Captured pieces (shown in side panels)
captured_pieces_white = []  # Pieces white has captured
captured_pieces_black = []  # Pieces black has captured

# Move history in chess notation (e.g., "e4", "Nf3", "O-O")
move_history = []

# Timer system (5 minutes = 300 seconds for each player)
white_time = 300  # Time remaining for white (in seconds)
black_time = 300  # Time remaining for black (in seconds)
timer_started = False  # Timer only starts after the first move

# Turn management
# turn_step: 0 = white selecting piece, 1 = white selecting destination,
#            2 = black selecting piece, 3 = black selecting destination
turn_step = 0

# Selection and moves
selection = 100  # Index of currently selected piece (100 = no selection)
valid_moves = []  # List of valid destination squares for selected piece

# Animation counter for visual effects (like check indicator flashing)
counter = 0

# Game over state
winner = ''  # 'white', 'black', or 'draw'
game_over = False

# Piece type lookup (used for indexing into image arrays)
piece_list = ['pawn', 'queen', 'bishop', 'king', 'knight', 'rook']

# =============================================================================
# CASTLING STATE - Tracks whether pieces have moved
# =============================================================================
# Castling is only allowed if:
# 1. King hasn't moved (king: False)
# 2. Relevant rook hasn't moved (kingside_rook/queenside_rook: False)
# 3. Path between them is clear
# 4. King doesn't pass through or into check
white_castle_state = {'king': False, 'kingside_rook': False, 'queenside_rook': False}
black_castle_state = {'king': False, 'kingside_rook': False, 'queenside_rook': False}

# =============================================================================
# FIDE CHESS RULES STATE
# =============================================================================
# These variables track special chess rules for legal play

# En Passant: Special pawn capture that can occur immediately after a pawn moves two squares
en_passant_target = None  # Coordinate where en passant capture is possible (or None)

# Fifty-Move Rule: Game is drawn if 50 moves occur without a pawn move or capture
halfmove_clock = 0  # Counts halfmoves since last pawn move or capture

# Threefold Repetition: Game is drawn if the same position occurs three times
position_history = []  # List of position hashes to detect repetition

# =============================================================================
# STOCKFISH AI ENGINE
# =============================================================================
# Manages communication with the Stockfish chess engine (external program)

# Path to the Stockfish executable
STOCKFISH_PATH = os.path.join('assets', 'stockfish', 'stockfish-windows-x86-64-avx2.exe')

# UCI move history for Stockfish (Universal Chess Interface format)
# Stockfish needs the full game history to understand the current position
uci_moves = []  # Example: ['e2e4', 'e7e5', 'g1f3']

class StockfishEngine:
    """
    Wrapper for the Stockfish chess engine.
    Communicates using the UCI (Universal Chess Interface) protocol.
    Runs in a separate process and uses threading for non-blocking communication.
    """
    
    def __init__(self, path=STOCKFISH_PATH):
        """Initialize and start the Stockfish engine"""
        self.path = path  # Path to Stockfish executable
        self.process = None  # subprocess.Popen object
        self.queue = queue.Queue()  # Thread-safe queue for engine output
        self.ready = False  # Whether engine is initialized and ready
        self._start()
    
    def _start(self):
        """Launch the Stockfish process and initialize UCI communication"""
        try:
            # Start Stockfish as a subprocess
            self.process = subprocess.Popen(
                [self.path],
                stdin=subprocess.PIPE,  # We write commands to engine
                stdout=subprocess.PIPE,  # We read responses from engine
                stderr=subprocess.STDOUT,
                universal_newlines=True,  # Text mode instead of bytes
                bufsize=1  # Line buffered
            )
            
            # Start background thread to read engine output
            self.thread = threading.Thread(target=self._reader, daemon=True)
            self.thread.start()
            
            # Initialize UCI protocol
            self._send("uci")
            time.sleep(0.1)  # Give engine time to initialize
            self.ready = True
        except Exception as e:
            print(f"Failed to start Stockfish: {e}")
            self.ready = False
    
    def _send(self, cmd):
        """Send a command to the Stockfish engine"""
        if self.process:
            self.process.stdin.write(cmd + '\n')
            self.process.stdin.flush()
    
    def _reader(self):
        """Background thread that reads engine output and puts it in a queue"""
        while self.process:
            line = self.process.stdout.readline()
            if line:
                self.queue.put(line.strip())
    
    def set_position(self, moves):
        """
        Tell Stockfish the current board position using move history.
        moves: List of moves in UCI format (e.g., ['e2e4', 'e7e5'])
        """
        if moves:
            self._send(f"position startpos moves {' '.join(moves)}")
        else:
            self._send("position startpos")  # Starting position
    
    def set_skill(self, level: int):
        """
        Set Stockfish skill level (0-20).
        0 = weakest (beginner), 20 = strongest (grandmaster+)
        """
        try:
            level = max(0, min(20, int(level)))  # Clamp to valid range
        except Exception:
            level = 10  # Default to medium
        self._send(f"setoption name Skill Level value {level}")

    def set_option(self, name: str, value):
        """Send a generic UCI option command to Stockfish"""
        self._send(f"setoption name {name} value {value}")

    def set_limit_strength(self, enable: bool):
        """Enable/disable ELO-based strength limiting"""
        self.set_option("UCI_LimitStrength", "true" if enable else "false")

    def set_elo(self, elo: int):
        """
        Set target ELO rating for the engine.
        Only works when UCI_LimitStrength is enabled.
        Range: 600-3000 (800 = beginner, 1300 = intermediate, 1800+ = advanced)
        """
        try:
            elo = int(elo)
        except Exception:
            elo = 1300
        elo = max(600, min(3000, elo))  # Clamp to Stockfish's supported range
        self.set_option("UCI_Elo", elo)

    def set_contempt(self, value: int):
        """
        Set contempt value (how much engine values avoiding draws).
        0 = neutral, positive = avoid draws, negative = accept draws
        """
        try:
            value = int(value)
        except Exception:
            value = 0
        self.set_option("Contempt", value)

    def apply_profile(self, profile: dict):
        """
        Apply a complete difficulty profile to the engine.
        Profile should contain: skill, limit_strength, elo, contempt
        """
        if not profile:
            return
        self.set_skill(profile.get('skill', 10))
        self.set_limit_strength(profile.get('limit_strength', True))
        self.set_elo(profile.get('elo', 1300))
        self.set_contempt(profile.get('contempt', 0))
    
    def get_bestmove(self, movetime=2000):
        """
        Ask Stockfish for the best move in the current position.
        movetime: How long the engine should think (milliseconds)
        Returns: Move in UCI format (e.g., 'e2e4') or None if failed
        """
        self._send(f"go movetime {movetime}")
        start = time.time()
        
        # Wait up to 5 seconds for the engine to respond
        while time.time() - start < 5:
            try:
                line = self.queue.get(timeout=0.1)
                # Engine responds with "bestmove e2e4" (for example)
                if line.startswith('bestmove'):
                    parts = line.split()
                    if len(parts) > 1:
                        return parts[1]  # Return just the move part
            except queue.Empty:
                continue
        return None  # Timeout or error
    
    def quit(self):
        """Shut down the Stockfish engine"""
        if self.process:
            self._send("quit")
            self.process.terminate()

# Initialize Stockfish engine at program start
try:
    stockfish = StockfishEngine()
    # Apply the initial difficulty setting (Medium by default)
    stockfish.apply_profile(DIFFICULTY_PROFILES.get(difficulty_choice, DIFFICULTY_PROFILES['M']))
except:
    stockfish = None
    print("Warning: Stockfish not available")

# =============================================================================
# UCI NOTATION HELPERS
# =============================================================================
# UCI (Universal Chess Interface) is the standard format for chess moves
# Example: moving from e2 to e4 is written as "e2e4"

def coords_to_uci(start, end):
    """
    Convert board coordinates to UCI notation.
    Example: (4, 6) to (4, 4) becomes 'e2e4'
    """
    files = 'abcdefgh'  # Columns (a-h)
    ranks = '87654321'  # Rows (8-1, where 8 is top)
    return files[start[0]] + ranks[start[1]] + files[end[0]] + ranks[end[1]]

def uci_to_coords(uci_move):
    """
    Convert UCI notation to board coordinates.
    Example: 'e2e4' becomes ((4,6), (4,4))
    """
    files = 'abcdefgh'
    ranks = '87654321'
    sx = files.index(uci_move[0])  # Start file
    sy = ranks.index(uci_move[1])  # Start rank
    ex = files.index(uci_move[2])  # End file
    ey = ranks.index(uci_move[3])  # End rank
    return (sx, sy), (ex, ey)

# =============================================================================
# ASSET LOADING - Chess piece images
# =============================================================================
def load_scaled(path, size):
    """
    Load and scale an image for optimal performance.
    convert_alpha() makes blitting (drawing) much faster by converting
    the image to the same pixel format as the display.
    """
    img = pygame.image.load(path).convert_alpha()
    scaled = pygame.transform.scale(img, size)
    return scaled.convert_alpha()  # Convert again after scaling

# Load all piece images (bq = black queen, wp = white pawn, etc.)
black_queen = load_scaled("bq.png", (80, 80))
black_bishop = load_scaled("bb.png", (80, 80))
black_king = load_scaled("bk.png", (80, 80))
black_knight = load_scaled("bkn.png", (80, 80))
black_pawn = load_scaled("bp.png", (60, 60))  # Pawns are slightly smaller
black_rook = load_scaled("br.png", (80, 80))

white_queen = load_scaled("wq.png", (80, 80))
white_bishop = load_scaled("wb.png", (80, 80))
white_king = load_scaled("wk.png", (80, 80))
white_knight = load_scaled("wkn.png", (80, 80))
white_pawn = load_scaled("wp.png", (60, 60))
white_rook = load_scaled("wr.png", (80, 80))

# Image arrays indexed by piece_list order: ['pawn', 'queen', 'bishop', 'king', 'knight', 'rook']
white_images = [white_pawn, white_queen, white_bishop, white_king, white_knight, white_rook]
black_images = [black_pawn, black_queen, black_bishop, black_king, black_knight, black_rook]

# =============================================================================
# MOVE GENERATION - Calculate legal moves for each piece type
# =============================================================================
# Each function returns a list of valid destination coordinates for a piece
def check_pawn(position, color):
    """
    Calculate valid moves for a pawn.
    Pawns move forward 1 square (or 2 from starting position),
    capture diagonally, and can perform en passant.
    """
    moves_list = []
    
    if color == 'white':
        # White pawns move upward (decreasing y)
        
        # Move forward one square if empty
        if (position[0], position[1] - 1) not in white_locations and \
           (position[0], position[1] - 1) not in black_locations and position[1] > 0:
            moves_list.append((position[0], position[1] - 1))
        
        # Move forward two squares from starting position (rank 6)
        if position[1] == 6:
            mid = (position[0], position[1] - 1)
            two = (position[0], position[1] - 2)
            if mid not in white_locations and mid not in black_locations and \
               two not in white_locations and two not in black_locations:
                moves_list.append(two)
        
        # Diagonal captures
        if (position[0] + 1, position[1] - 1) in black_locations:
            moves_list.append((position[0] + 1, position[1] - 1))
        if (position[0] - 1, position[1] - 1) in black_locations:
            moves_list.append((position[0] - 1, position[1] - 1))
        
        # En passant: Special pawn capture
        if en_passant_target is not None:
            if (position[0] + 1, position[1] - 1) == en_passant_target or \
               (position[0] - 1, position[1] - 1) == en_passant_target:
                moves_list.append(en_passant_target)
    
    else:  # Black pawns
        # Black pawns move downward (increasing y)
        
        # Move forward one square if empty
        if (position[0], position[1] + 1) not in white_locations and \
           (position[0], position[1] + 1) not in black_locations and position[1] < 7:
            moves_list.append((position[0], position[1] + 1))
        
        # Move forward two squares from starting position (rank 1)
        if position[1] == 1:
            mid = (position[0], position[1] + 1)
            two = (position[0], position[1] + 2)
            if mid not in white_locations and mid not in black_locations and \
               two not in white_locations and two not in black_locations:
                moves_list.append(two)
        
        # Diagonal captures
        if (position[0] + 1, position[1] + 1) in white_locations:
            moves_list.append((position[0] + 1, position[1] + 1))
        if (position[0] - 1, position[1] + 1) in white_locations:
            moves_list.append((position[0] - 1, position[1] + 1))
        
        # En passant: Special pawn capture
        if en_passant_target is not None:
            if (position[0] + 1, position[1] + 1) == en_passant_target or \
               (position[0] - 1, position[1] + 1) == en_passant_target:
                moves_list.append(en_passant_target)
    
    return moves_list
def check_options(pieces, locations, color):
    """
    Generate all possible moves for all pieces of one color.
    Returns a list of move lists (one per piece).
    Example: [[e4, e5], [Nf3], ...] for each piece's possible moves
    """
    all_moves_list = []
    
    for i in range(len(pieces)):
        location = locations[i]
        piece = pieces[i]
        
        # Call the appropriate move generation function for this piece type
        if piece == 'pawn': 
            moves_list = check_pawn(location, color)
        elif piece == 'rook': 
            moves_list = check_rook(location, color)
        elif piece == 'knight': 
            moves_list = check_knight(location, color)
        elif piece == 'bishop': 
            moves_list = check_bishop(location, color)
        elif piece == 'queen': 
            moves_list = check_queen(location, color)
        elif piece == 'king': 
            moves_list = check_king(location, color)
        else: 
            moves_list = []
        
        all_moves_list.append(moves_list)
    
    return all_moves_list
def check_king(position, color):
    """
    Calculate valid moves for the king.
    Kings move one square in any direction and can castle under certain conditions.
    """
    moves_list = []
    friends_list = white_locations if color == 'white' else black_locations
    enemies_list = black_locations if color == 'white' else white_locations
    friends_pieces = white_pieces if color == 'white' else black_pieces
    castle_state = white_castle_state if color == 'white' else black_castle_state
    back_rank = 7 if color == 'white' else 0  # King starts at rank 7 (white) or 0 (black)

    # Normal king moves: one square in any direction (8 possibilities)
    targets = [(1, 0), (1, 1), (1, -1), (-1, 0), (-1, 1), (-1, -1), (0, 1), (0, -1)]
    for dx, dy in targets:
        tx, ty = position[0] + dx, position[1] + dy
        # Must be on board and not occupied by friendly piece
        if (tx, ty) not in friends_list and 0 <= tx <= 7 and 0 <= ty <= 7:
            moves_list.append((tx, ty))

    # CASTLING: Special move where king and rook move simultaneously
    # Only check castling if king hasn't moved and is in starting position
    if position == (4, back_rank) and not castle_state['king']:
        # Kingside castling - check rook is in position and path is clear
        if not castle_state['kingside_rook']:
            # Verify there's actually a rook at (7, back_rank)
            if (7, back_rank) in friends_list:
                rook_idx = friends_list.index((7, back_rank))
                if friends_pieces[rook_idx] == 'rook':
                    # Check if squares between king and rook are empty (f and g files)
                    path_clear = all((x, back_rank) not in friends_list and 
                                   (x, back_rank) not in enemies_list 
                                   for x in range(5, 7))
                    if path_clear:
                        moves_list.append((6, back_rank))
        
        # Queenside castling - check rook is in position and path is clear
        if not castle_state['queenside_rook']:
            # Verify there's actually a rook at (0, back_rank)
            if (0, back_rank) in friends_list:
                rook_idx = friends_list.index((0, back_rank))
                if friends_pieces[rook_idx] == 'rook':
                    # Check if squares between king and rook are empty (b, c, d files)
                    path_clear = all((x, back_rank) not in friends_list and 
                                   (x, back_rank) not in enemies_list 
                                   for x in range(1, 4))
                    if path_clear:
                        moves_list.append((2, back_rank))

    return moves_list
def check_queen(position, color): return check_bishop(position, color) + check_rook(position, color)
def check_bishop(position, color):
    moves_list = []
    friends_list = white_locations if color == 'white' else black_locations
    enemies_list = black_locations if color == 'white' else white_locations
    for i in range(4):
        path = True
        chain = 1
        if i == 0: x, y = 1, -1
        elif i == 1: x, y = -1, -1
        elif i == 2: x, y = 1, 1
        else: x, y = -1, 1
        while path:
            tx, ty = position[0] + chain * x, position[1] + chain * y
            if (tx, ty) not in friends_list and 0 <= tx <= 7 and 0 <= ty <= 7:
                moves_list.append((tx, ty))
                if (tx, ty) in enemies_list: path = False
                chain += 1
            else: path = False
    return moves_list
def check_rook(position, color):
    moves_list = []
    friends_list = white_locations if color == 'white' else black_locations
    enemies_list = black_locations if color == 'white' else white_locations
    for i in range(4):
        path = True
        chain = 1
        if i == 0: x, y = 0, 1
        elif i == 1: x, y = 0, -1
        elif i == 2: x, y = 1, 0
        else: x, y = -1, 0
        while path:
            tx, ty = position[0] + chain * x, position[1] + chain * y
            if (tx, ty) not in friends_list and 0 <= tx <= 7 and 0 <= ty <= 7:
                moves_list.append((tx, ty))
                if (tx, ty) in enemies_list: path = False
                chain += 1
            else: path = False
    return moves_list
def check_knight(position, color):
    moves_list = []
    friends_list = white_locations if color == 'white' else black_locations
    targets = [(1, 2), (1, -2), (2, 1), (2, -1), (-1, 2), (-1, -2), (-2, 1), (-2, -1)]
    for dx, dy in targets:
        tx, ty = position[0] + dx, position[1] + dy
        if (tx, ty) not in friends_list and 0 <= tx <= 7 and 0 <= ty <= 7: moves_list.append((tx, ty))
    return moves_list
def get_notation(start_pos, end_pos, piece, is_capture):
    files, ranks = 'abcdefgh', '87654321'
    piece_letter = {'queen': 'Q', 'king': 'K', 'bishop': 'B', 'knight': 'N', 'rook': 'R'}.get(piece, '')
    dest_square = f"{files[end_pos[0]]}{ranks[end_pos[1]]}"
    if piece == 'pawn': return f"{files[start_pos[0]]}x{dest_square}" if is_capture else dest_square
    return f"{piece_letter}{'x' if is_capture else ''}{dest_square}"
def check_valid_moves():
    if selection == 100:
        return []
    if turn_step < 2:
        raw_moves = white_options[selection]
        return [m for m in raw_moves if not simulate_move_and_in_check('white', selection, m)]
    else:
        raw_moves = black_options[selection]
        return [m for m in raw_moves if not simulate_move_and_in_check('black', selection, m)]
def find_king_loc(pieces, locations):
    if 'king' in pieces:
        return locations[pieces.index('king')]
    return None



def square_attacked_by(options, square):
    return any(square in opts for opts in options)

def is_position_under_attack(pos, enemy_pieces, enemy_locs, occupied=None, enemy_color=None):
    """Check if a position is under attack by enemy pieces, accounting for blocking.
    Parameters:
      - pos: (x,y) tuple to test
      - enemy_pieces, enemy_locs: parallel lists for the attacking side
      - occupied: optional set of all occupied squares to use (for simulation). If None, use current board.
      - enemy_color: 'white' or 'black' for pawn directions. If None, infer from context (falls back to current board lists).
    """
    # Build occupied squares set for blocking detection
    occ = occupied if occupied is not None else set(white_locations + black_locations)

    # Determine enemy color if not provided (avoid relying on globals during simulation)
    if enemy_color is None:
        # Heuristic fallback: if any of the enemy_locs are in current white_locations -> white; else black
        if any(loc in white_locations for loc in enemy_locs):
            enemy_color = 'white'
        else:
            enemy_color = 'black'
    
    for piece, (ex, ey) in zip(enemy_pieces, enemy_locs):
        # Pawn attacks (direction depends on piece color - white pawns attack up, black pawns attack down)
        if piece == 'pawn':
            if enemy_color == 'white':
                # White pawn attacks diagonally upward (toward decreasing y)
                if (ex - 1, ey - 1) == pos or (ex + 1, ey - 1) == pos:
                    return True
            else:
                # Black pawn attacks diagonally downward (toward increasing y)
                if (ex - 1, ey + 1) == pos or (ex + 1, ey + 1) == pos:
                    return True
        
        # Knight attacks
        elif piece == 'knight':
            knight_moves = [(ex+1, ey+2), (ex+2, ey+1), (ex+2, ey-1), (ex+1, ey-2),
                           (ex-1, ey-2), (ex-2, ey-1), (ex-2, ey+1), (ex-1, ey+2)]
            if pos in knight_moves:
                return True
        
        # King attacks
        elif piece == 'king':
            if abs(pos[0] - ex) <= 1 and abs(pos[1] - ey) <= 1:
                return True
        
        # Sliding pieces: rook, bishop, queen
        elif piece in ('rook', 'bishop', 'queen'):
            # Determine which directions to check
            directions = []
            if piece in ('rook', 'queen'):
                directions.extend([(1, 0), (-1, 0), (0, 1), (0, -1)])  # Rook directions
            if piece in ('bishop', 'queen'):
                directions.extend([(1, 1), (1, -1), (-1, 1), (-1, -1)])  # Bishop directions
            
            # Check each direction for line of attack
            for dx, dy in directions:
                x, y = ex + dx, ey + dy
                while 0 <= x <= 7 and 0 <= y <= 7:
                    if (x, y) == pos:
                        return True  # Found the target square
                    if (x, y) in occ and (x, y) != pos:
                        break  # Path is blocked by another piece
                    x += dx
                    y += dy
    
    return False

def simulate_move_and_in_check(color, idx, dest):
    # Copy current state
    wp, wl = white_pieces[:], white_locations[:]
    bp, bl = black_pieces[:], black_locations[:]
    piece = wp[idx] if color == 'white' else bp[idx]
    start = wl[idx] if color == 'white' else bl[idx]

    # Castling validation - must check king isn't in check, doesn't pass through check, and doesn't land in check
    if piece == 'king':
        castle_state = white_castle_state if color == 'white' else black_castle_state
        back_rank = 7 if color == 'white' else 0
        enemies = bp if color == 'white' else wp
        enemy_locs = bl if color == 'white' else wl
        occ = set(wl + bl)
        enemy_color = 'black' if color == 'white' else 'white'
        
        # Check if this is a castling move
        if not castle_state['king'] and start == (4, back_rank):
            if dest == (6, back_rank):  # Kingside castling
                # King must not be in check, pass through check, or end in check
                for x in [4, 5, 6]:  # Check squares e1, f1, g1 (or e8, f8, g8 for black)
                    if is_position_under_attack((x, back_rank), enemies, enemy_locs, occupied=occ, enemy_color=enemy_color):
                        return True  # Can't castle through or into check
                # Also need to verify rook hasn't moved (checked in check_king already)
                return False  # Castling is safe
            elif dest == (2, back_rank):  # Queenside castling
                # King must not be in check, pass through check, or end in check
                for x in [4, 3, 2]:  # Check squares e1, d1, c1 (or e8, d8, c8 for black)
                    if is_position_under_attack((x, back_rank), enemies, enemy_locs, occupied=occ, enemy_color=enemy_color):
                        return True  # Can't castle through or into check
                return False  # Castling is safe

    # Regular move simulation
    if color == 'white':
        # Handle en passant capture in simulation
        if piece == 'pawn' and dest == en_passant_target:
            ep_capture_loc = (dest[0], dest[1] + 1)
            if ep_capture_loc in bl:
                cap_i = bl.index(ep_capture_loc)
                bl.pop(cap_i)
                bp.pop(cap_i)
        elif dest in bl:
            cap_i = bl.index(dest)
            bl.pop(cap_i)
            bp.pop(cap_i)
        wl[idx] = dest
        king_sq = find_king_loc(wp, wl)
        occ = set(wl + bl)
        return is_position_under_attack(king_sq, bp, bl, occupied=occ, enemy_color='black')
    else:
        # Handle en passant capture in simulation
        if piece == 'pawn' and dest == en_passant_target:
            ep_capture_loc = (dest[0], dest[1] - 1)
            if ep_capture_loc in wl:
                cap_i = wl.index(ep_capture_loc)
                wl.pop(cap_i)
                wp.pop(cap_i)
        elif dest in wl:
            cap_i = wl.index(dest)
            wl.pop(cap_i)
            wp.pop(cap_i)
        bl[idx] = dest
        king_sq = find_king_loc(bp, bl)
        occ = set(wl + bl)
        return is_position_under_attack(king_sq, wp, wl, occupied=occ, enemy_color='white')

# -----------------------------
# FIDE Rules Helpers
# -----------------------------
def get_position_hash():
    """Generate a hash of the current position for repetition detection"""
    # Simple hash: sort pieces and locations, convert to tuple
    white_state = tuple(sorted(zip(white_pieces, white_locations)))
    black_state = tuple(sorted(zip(black_pieces, black_locations)))
    return (white_state, black_state, turn_step % 2, en_passant_target, 
            white_castle_state['king'], white_castle_state['kingside_rook'], white_castle_state['queenside_rook'],
            black_castle_state['king'], black_castle_state['kingside_rook'], black_castle_state['queenside_rook'])

def check_threefold_repetition():
    """Check if current position has occurred 3 times"""
    current_pos = get_position_hash()
    return position_history.count(current_pos) >= 3

def check_insufficient_material():
    """Check if neither side has enough material to checkmate"""
    # King vs King
    if len(white_pieces) == 1 and len(black_pieces) == 1:
        return True
    
    # King + minor piece vs King
    if len(white_pieces) == 1 and len(black_pieces) == 2:
        if 'bishop' in black_pieces or 'knight' in black_pieces:
            return True
    if len(black_pieces) == 1 and len(white_pieces) == 2:
        if 'bishop' in white_pieces or 'knight' in white_pieces:
            return True
    
    # King + two knights vs King (cannot force mate without pawn)
    if len(white_pieces) == 3 and white_pieces.count('knight') == 2 and 'king' in white_pieces and len(black_pieces) == 1:
        return True
    if len(black_pieces) == 3 and black_pieces.count('knight') == 2 and 'king' in black_pieces and len(white_pieces) == 1:
        return True
    
    # King + Bishop vs King + Bishop (same color squares)
    if len(white_pieces) == 2 and len(black_pieces) == 2:
        if 'bishop' in white_pieces and 'bishop' in black_pieces:
            w_bishop_idx = white_pieces.index('bishop')
            b_bishop_idx = black_pieces.index('bishop')
            w_square_color = (white_locations[w_bishop_idx][0] + white_locations[w_bishop_idx][1]) % 2
            b_square_color = (black_locations[b_bishop_idx][0] + black_locations[b_bishop_idx][1]) % 2
            if w_square_color == b_square_color:
                return True
    
    return False

def has_legal_moves(color):
    """Check if the specified color has any legal moves"""
    pieces = white_pieces if color == 'white' else black_pieces
    locations = white_locations if color == 'white' else black_locations
    options = check_options(pieces, locations, color)
    
    for idx, moves in enumerate(options):
        for move in moves:
            if not simulate_move_and_in_check(color, idx, move):
                return True
    return False

def check_stalemate():
    """Check if current player is stalemated (no legal moves but not in check)"""
    current_color = 'white' if turn_step < 2 else 'black'
    current_pieces = white_pieces if turn_step < 2 else black_pieces
    current_locs = white_locations if turn_step < 2 else black_locations
    enemy_pieces = black_pieces if turn_step < 2 else white_pieces
    enemy_locs = black_locations if turn_step < 2 else white_locations
    
    # Find king and check if in check
    king_loc = find_king_loc(current_pieces, current_locs)
    if king_loc and is_position_under_attack(king_loc, enemy_pieces, enemy_locs,
                                            occupied=set(white_locations + black_locations),
                                            enemy_color=('black' if turn_step < 2 else 'white')):
        return False  # In check, so not stalemate
    
    # Check if any legal moves exist
    return not has_legal_moves(current_color)

def check_checkmate():
    """Check if current player is checkmated"""
    current_color = 'white' if turn_step < 2 else 'black'
    current_pieces = white_pieces if turn_step < 2 else black_pieces
    current_locs = white_locations if turn_step < 2 else black_locations
    enemy_pieces = black_pieces if turn_step < 2 else white_pieces
    enemy_locs = black_locations if turn_step < 2 else white_locations
    
    # Find king and check if in check
    king_loc = find_king_loc(current_pieces, current_locs)
    if not king_loc or not is_position_under_attack(king_loc, enemy_pieces, enemy_locs,
                                                    occupied=set(white_locations + black_locations),
                                                    enemy_color=('black' if turn_step < 2 else 'white')):
        return False  # Not in check
    
    # In check - see if any legal moves exist
    return not has_legal_moves(current_color)



# -----------------------------
# Drawing
# -----------------------------
def draw_board():
    # Blit the static background which includes board, panels and grid lines
    screen.blit(static_bg, (0, 0))

    status_text_options = ['White to Move', 'White: Select Destination', 'Black to Move', 'Black: Select Destination']
    # Draw status with a subtle shadow (use smaller font now)
    status_text = status_text_options[turn_step]
    status_shadow = small_font.render(status_text, True, 'gray20')
    status_render = small_font.render(status_text, True, 'black')
    screen.blit(status_shadow, (22, 832))
    screen.blit(status_render, (20, 830))

    # Draw timers on the bottom panel with cached surfaces
    global last_white_time_str, last_black_time_str, cached_white_timer, cached_black_timer
    white_minutes = white_time // 60 if white_time >= 0 else 0
    white_seconds = white_time % 60 if white_time >= 0 else 0
    white_time_str = f'{white_minutes}:{white_seconds:02}'
    if white_time_str != last_white_time_str or cached_white_timer is None:
        cached_white_timer = font.render(white_time_str, True, 'black')
        last_white_time_str = white_time_str
    
    black_minutes = black_time // 60 if black_time >= 0 else 0
    black_seconds = black_time % 60 if black_time >= 0 else 0
    black_time_str = f'{black_minutes}:{black_seconds:02}'
    if black_time_str != last_black_time_str or cached_black_timer is None:
        cached_black_timer = font.render(black_time_str, True, 'black')
        last_black_time_str = black_time_str

    screen.blit(font.render('White Time:', True, 'black'), (1180, 820))
    screen.blit(cached_white_timer, (1300, 820))
    screen.blit(font.render('Black Time:', True, 'black'), (1180, 855))
    screen.blit(cached_black_timer, (1300, 855))

    # Difficulty buttons (E, M, H)
    btn_w, btn_h, gap, start_x, start_y = 30, 30, 10, 520, 835
    labels = ['E', 'M', 'H']
    for i, lbl in enumerate(labels):
        r = pygame.Rect(start_x + i * (btn_w + gap), start_y, btn_w, btn_h)
        is_active = (lbl == difficulty_choice)
        fill = 'light green' if is_active else 'light gray'
        pygame.draw.rect(screen, fill, r)
        pygame.draw.rect(screen, 'black', r, 2)
        # Draw label centered
        t = small_font.render(lbl, True, 'black')
        tr = t.get_rect(center=r.center)
        screen.blit(t, tr)
    # Label
    screen.blit(small_font.render('AI:', True, 'black'), (start_x - 35, start_y + 5))


    # Draw a single Restart button centered at the bottom
    restart_rect = pygame.Rect(650, 820, 120, 60)
    pygame.draw.rect(screen, 'light gray', restart_rect)
    pygame.draw.rect(screen, 'black', restart_rect, 2)
    # Center the text in the button
    restart_text = font.render('Restart', True, 'black')
    restart_shadow = font.render('Restart', True, 'gray20')
    text_rect = restart_text.get_rect(center=restart_rect.center)
    screen.blit(restart_shadow, (text_rect.x + 2, text_rect.y + 2))
    screen.blit(restart_text, text_rect)

    # Draw only two-player chess specific UI elements here if needed

    # Always show promotion panel on far-left column (clickable only when unlocked)
    draw_promotion_ui()

def draw_promotion_ui():
    """
    Draw promotion choices for both sides:
    - White: far-left column rows 2-5
    - Black: far-right column rows 2-5
    Always visible. Unlocks (highlight + full opacity + clickable) only when that color is promoting.
    """
    # Left (white)
    left_active = promotion_pending and promotion_color == 'white'
    for i, piece in enumerate(promotion_choices):
        row = 2 + i
        rect = pygame.Rect(0, row * CELL, CELL, CELL)
        fill = pygame.Color('lightyellow') if left_active else pygame.Color('lightgray')
        pygame.draw.rect(screen, fill, rect)
        pygame.draw.rect(screen, pygame.Color('black'), rect, 2)
        idx = piece_list.index(piece)
        img = white_images[idx]
        if not left_active:
            img = img.copy(); img.set_alpha(100)
        screen.blit(img, (rect.x + 10, rect.y + 10))

    # Right (black)
    right_active = promotion_pending and promotion_color == 'black'
    right_col_x = BOARD_X_OFFSET + BOARD_W + RIGHT_PANEL_WIDTH - CELL
    for i, piece in enumerate(promotion_choices):
        row = 2 + i
        rect = pygame.Rect(right_col_x, row * CELL, CELL, CELL)
        fill = pygame.Color('lightyellow') if right_active else pygame.Color('lightgray')
        pygame.draw.rect(screen, fill, rect)
        pygame.draw.rect(screen, pygame.Color('black'), rect, 2)
        idx = piece_list.index(piece)
        img = black_images[idx]
        if not right_active:
            img = img.copy(); img.set_alpha(100)
        screen.blit(img, (rect.x + 10, rect.y + 10))


def draw_pieces():
    for i in range(len(white_pieces)):
        # Skip the animating piece
        if animating and anim_data.get('color') == 'white' and anim_data.get('index') == i:
            continue
        idx = piece_list.index(white_pieces[i])
        x, y = white_locations[i][0] * CELL + BOARD_X_OFFSET, white_locations[i][1] * CELL
        if white_pieces[i] == 'pawn': screen.blit(white_pawn, (x + 22, y + 20))
        else: screen.blit(white_images[idx], (x + 10, y + 10))
        if turn_step < 2 and selection == i: pygame.draw.rect(screen, 'red', [x, y, CELL, CELL], 2)

    for i in range(len(black_pieces)):
        # Skip the animating piece
        if animating and anim_data.get('color') == 'black' and anim_data.get('index') == i:
            continue
        idx = piece_list.index(black_pieces[i])
        x, y = black_locations[i][0] * CELL + BOARD_X_OFFSET, black_locations[i][1] * CELL
        if black_pieces[i] == 'pawn': screen.blit(black_pawn, (x + 22, y + 20))
        else: screen.blit(black_images[idx], (x + 10, y + 10))
        if turn_step >= 2 and selection == i: pygame.draw.rect(screen, 'blue', [x, y, CELL, CELL], 2)
    
    # Draw animating piece on top
    if animating and 'x' in anim_data and 'y' in anim_data:
        piece_type = anim_data.get('piece')
        color = anim_data.get('color')
        x, y = anim_data['x'], anim_data['y']
        
        if color == 'white':
            if piece_type == 'pawn':
                screen.blit(white_pawn, (x + 22, y + 20))
            else:
                idx = piece_list.index(piece_type)
                screen.blit(white_images[idx], (x + 10, y + 10))
        else:
            if piece_type == 'pawn':
                screen.blit(black_pawn, (x + 22, y + 20))
            else:
                idx = piece_list.index(piece_type)
                screen.blit(black_images[idx], (x + 10, y + 10))

def draw_captured():
    # Left side captured pieces (white captures) start at column 1 to keep far-left column free
    left_start_x = CELL  # reserve col 0 for promotion choices
    for i, piece in enumerate(captured_pieces_black):
        idx = piece_list.index(piece)
        image = white_images[idx]
        col, row = i // 8, i % 8
        x, y = left_start_x + (col * CELL) + 10, (row * CELL) + 10
        screen.blit(image, (x, y))
        
    right_panel_x = BOARD_X_OFFSET + BOARD_W
    # Keep far-right column free for black promotion; use only the first column for captured white pieces
    for i, piece in enumerate(captured_pieces_white):
        idx = piece_list.index(piece)
        image = black_images[idx]
        row = i % 8
        x, y = right_panel_x + 10, (row * CELL) + 10
        screen.blit(image, (x, y))

def draw_history():
    x_offset = WIDTH - 200  # Move history farther right
    y_offset = 0
    for i in range(0, len(move_history), 2):
        move_num = (i // 2) + 1
        white_move = move_history[i]
        black_move = move_history[i+1] if i + 1 < len(move_history) else ''
        move_text = f'{move_num}. {white_move: <6} {black_move: <6}'
        screen.blit(small_font.render(move_text, True, 'black'), (x_offset, 0 + y_offset * 20))
        y_offset += 1

def draw_valid(moves):
    color = 'red' if turn_step < 2 else 'blue'
    for m in moves:
        x = m[0] * CELL + 50 + BOARD_X_OFFSET
        y = m[1] * CELL + 50
        pygame.draw.circle(screen, color, (x, y), 5)

def draw_check():
    if turn_step < 2:
        if 'king' in white_pieces:
            king_loc = white_locations[white_pieces.index('king')]
            if any(king_loc in opt for opt in black_options):
                if counter < 15:
                    x, y = king_loc[0] * CELL + BOARD_X_OFFSET, king_loc[1] * CELL
                    pygame.draw.rect(screen, 'darkred', [x, y, CELL, CELL], 5)
    else:
        if 'king' in black_pieces:
            king_loc = black_locations[black_pieces.index('king')]
            if any(king_loc in opt for opt in white_options):
                if counter < 15:
                    x, y = king_loc[0] * CELL + BOARD_X_OFFSET, king_loc[1] * CELL
                    pygame.draw.rect(screen, 'darkred', [x, y, CELL, CELL], 5)

def draw_animation():
    # Draw a moving piece if animating
    if not animating:
        return
    data = anim_data
    img = None
    piece = data.get('piece')
    color = data.get('color')
    x = data.get('x')
    y = data.get('y')
    if piece is None:
        return
    if color == 'black':
        idx = piece_list.index(piece)
        if piece == 'pawn': img = black_pawn
        else: img = black_images[idx]
    else:
        idx = piece_list.index(piece)
        if piece == 'pawn': img = white_pawn
        else: img = white_images[idx]
    # draw centered within the cell
    if img:
        # Center the sprite in the cell; pawns are smaller so offset differently
        if piece == 'pawn':
            off_x, off_y = 22, 20
        else:
            off_x, off_y = 10, 10
        screen.blit(img, (x + off_x, y + off_y))

def draw_game_over():
    pygame.draw.rect(screen, 'black', [400, 350, 400, 100])
    if winner == 'draw':
        screen.blit(font.render('Draw!', True, 'white'), (550, 370))
    else:
        screen.blit(font.render(f'{winner.title()} won the game!', True, 'white'), (450, 370))
    screen.blit(font.render('Press ENTER to Restart!', True, 'white'), (440, 410))

def animate_move(start_pos, end_pos, piece_type, color, piece_index):
    """
    Smoothly animate a piece moving from start to end position.
    The piece slides across the board over several frames.
    Also decrements the player's timer during the animation.
    """
    global animating, anim_data, white_time, black_time
    
    # Convert board coordinates to pixel coordinates
    start_x = start_pos[0] * CELL + BOARD_X_OFFSET
    start_y = start_pos[1] * CELL
    end_x = end_pos[0] * CELL + BOARD_X_OFFSET
    end_y = end_pos[1] * CELL
    
    # Calculate movement distance and steps
    dx = end_x - start_x
    dy = end_y - start_y
    distance = (dx**2 + dy**2)**0.5  # Pythagorean theorem
    
    if distance == 0:
        return  # No movement needed
    
    # Determine number of animation frames based on distance
    steps = int(distance / ANIMATION_SPEED) + 1
    dx_step = dx / steps  # Pixels to move per frame (x)
    dy_step = dy / steps  # Pixels to move per frame (y)
    
    # Set up animation state
    animating = True
    anim_data = {
        'piece': piece_type,
        'color': color,
        'index': piece_index,
        'x': start_x,
        'y': start_y
    }
    
    # Animate the move frame-by-frame
    accum_ms = 0  # Accumulator for timer countdown during animation
    for step in range(steps + 1):
        # Update piece position for this frame
        anim_data['x'] = start_x + dx_step * step
        anim_data['y'] = start_y + dy_step * step
        
        # Redraw the entire screen with piece in new position
        draw_board()
        draw_pieces()  # This function knows to draw animating piece separately
        draw_captured()
        draw_history()
        draw_check()
        pygame.display.flip()  # Show the new frame
        
        # Decrement timer during animation (so time passes visibly)
        dt = timer.tick(fps)  # Time since last frame (milliseconds)
        accum_ms += dt
        while accum_ms >= 1000:  # Every 1000ms (1 second)
            if color == 'white':
                white_time -= 1
            else:
                black_time -= 1
            accum_ms -= 1000
    
    # Animation complete
    animating = False
    anim_data = {}

def show_selection_animation(pos, color, duration_ms=1000):
    """
    Show a pulsing highlight around a piece for a specified duration.
    Used to show Stockfish "thinking" - which piece it's considering moving.
    The border pulses between bright and dim for visual interest.
    """
    global white_time, black_time
    
    start_time = pygame.time.get_ticks()  # Record start time
    x = pos[0] * CELL + BOARD_X_OFFSET  # Convert to pixel coordinates
    y = pos[1] * CELL
    accum_ms = 0  # Timer accumulator
    
    # Loop until duration has passed
    while pygame.time.get_ticks() - start_time < duration_ms:
        # Redraw everything
        draw_board()
        draw_pieces()
        draw_captured()
        draw_history()
        draw_check()
        
        # Draw pulsing selection box around the piece
        elapsed = pygame.time.get_ticks() - start_time
        # Pulse effect: brightness oscillates every 500ms
        alpha = int(128 + 127 * abs((elapsed % 500) - 250) / 250)
        border_color = (0, 0, 255) if color == 'black' else (255, 0, 0)
        pygame.draw.rect(screen, border_color, [x, y, CELL, CELL], 3)
        
        pygame.display.flip()
        
        # Decrement timer during animation
        dt = timer.tick(fps)
        accum_ms += dt
        while accum_ms >= 1000:
            if color == 'white':
                white_time -= 1
            else:
                black_time -= 1
            accum_ms -= 1000

# =============================================================================
# MAIN GAME LOOP
# =============================================================================
# This is the heart of the program - runs 60 times per second (60 FPS)
# Each iteration:
# 1. Processes user input (mouse clicks, keyboard)
# 2. Updates game state (move pieces, check for wins/draws, run AI)
# 3. Draws everything to the screen
# =============================================================================

# Pre-calculate all possible moves for both sides at startup
black_options = check_options(black_pieces, black_locations, 'black')
white_options = check_options(white_pieces, white_locations, 'white')

run = True  # Main loop control variable

while run:
    timer.tick(fps)  # Limit to 60 frames per second
    counter = (counter + 1) % 30  # Animation counter (cycles 0-29)
    
    # =========================================================================
    # DRAW EVERYTHING TO THE SCREEN
    # =========================================================================
    draw_board()  # Background, timers, status text, buttons
    draw_pieces()  # All chess pieces (handles animating pieces specially)
    draw_captured()  # Captured pieces in side panels
    draw_history()  # Move history in chess notation
    draw_check()  # Red highlight if king is in check
    
    # =========================================================================
    # CHECK FOR TIME EXPIRATION
    # =========================================================================
    if white_time <= 0:
        winner = 'black'
        game_over = True
    if black_time <= 0:
        winner = 'white'
        game_over = True

    # =========================================================================
    # SHOW VALID MOVES for selected piece (red/blue dots)
    # =========================================================================
    if not promotion_pending:
        if selection != 100:  # If a piece is selected
            valid_moves = check_valid_moves()  # Filter to only legal moves
            draw_valid(valid_moves)  # Draw dots on valid squares

    # =========================================================================
    # EVENT HANDLING - Process user input
    # =========================================================================
    for event in pygame.event.get():
        # Window close button
        if event.type == pygame.QUIT:
            run = False
        
        # Timer tick event (fires every 1 second when timer is active)
        if event.type == pygame.USEREVENT and not game_over:
            if turn_step < 2:
                white_time -= 1  # White's turn - decrease white's time
            else:
                black_time -= 1  # Black's turn - decrease black's time

        # Pawn promotion UI - player clicks on a piece to promote to (side columns rows 2-5)
        if promotion_pending and event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            mx, my = event.pos
            handled = False
            if promotion_color == 'white':
                # Left column
                for i, piece in enumerate(promotion_choices):
                    row = 2 + i
                    rect = pygame.Rect(0, row * CELL, CELL, CELL)
                    if rect.collidepoint(mx, my):
                        white_pieces[promotion_index] = piece
                        captured_pieces_black.append('pawn')
                        handled = True
                        break
            elif promotion_color == 'black':
                # Right column
                right_col_x = BOARD_X_OFFSET + BOARD_W + RIGHT_PANEL_WIDTH - CELL
                for i, piece in enumerate(promotion_choices):
                    row = 2 + i
                    rect = pygame.Rect(right_col_x, row * CELL, CELL, CELL)
                    if rect.collidepoint(mx, my):
                        black_pieces[promotion_index] = piece
                        captured_pieces_white.append('pawn')
                        handled = True
                        break
            if handled:
                # End promotion state
                promotion_pending = False
                promotion_color = None
                promotion_index = None
                promotion_location = None
                # Update move options after promotion
                black_options = check_options(black_pieces, black_locations, 'black')
                white_options = check_options(white_pieces, white_locations, 'white')

        if not promotion_pending and event.type == pygame.MOUSEBUTTONDOWN and event.button == 1 and not game_over:
            raw_x, raw_y = event.pos[0], event.pos[1]

            # Handle restart button click
            if 650 <= raw_x < 770 and 820 <= raw_y < 880:
                game_over, winner, turn_step, selection = False, '', 0, 100
                white_pieces = ['rook', 'knight', 'bishop', 'queen', 'king', 'bishop', 'knight', 'rook','pawn', 'pawn', 'pawn', 'pawn', 'pawn', 'pawn', 'pawn', 'pawn']
                white_locations = [(0, 7), (1, 7), (2, 7), (3, 7), (4, 7), (5, 7), (6, 7), (7, 7), (0, 6), (1, 6), (2, 6), (3, 6), (4, 6), (5, 6), (6, 6), (7, 6)]
                black_pieces = ['rook', 'knight', 'bishop', 'queen', 'king', 'bishop', 'knight', 'rook', 'pawn', 'pawn', 'pawn', 'pawn', 'pawn', 'pawn', 'pawn', 'pawn']
                black_locations = [(0, 0), (1, 0), (2, 0), (3, 0), (4, 0), (5, 0), (6, 0), (7, 0), (0, 1), (1, 1), (2, 1), (3, 1), (4, 1), (5, 1), (6, 1), (7, 1)]
                captured_pieces_white, captured_pieces_black, move_history = [], [], []
                # Reset timers on new game
                white_time = 300
                black_time = 300
                timer_started = False
                pygame.time.set_timer(pygame.USEREVENT, 0)  # Stop timer until first move
                black_options = check_options(black_pieces, black_locations, 'black')
                white_options = check_options(white_pieces, white_locations, 'white')
                # Reset promotion state
                promotion_pending = False
                promotion_color = None
                promotion_index = None
                promotion_location = None
                # Reset castling state
                white_castle_state.update({'king': False, 'kingside_rook': False, 'queenside_rook': False})
                black_castle_state.update({'king': False, 'kingside_rook': False, 'queenside_rook': False})
                # Reset FIDE rules state
                en_passant_target = None
                halfmove_clock = 0
                position_history = []
                uci_moves = []
            # Difficulty buttons (E/M/H) click area
            elif 520 <= raw_x < 520 + 3 * (30 + 10) and 835 <= raw_y < 835 + 30:
                rel_x = raw_x - 520
                idx = rel_x // (30 + 10)
                prev = difficulty_choice
                if idx == 0:
                    difficulty_choice = 'E'
                elif idx == 1:
                    difficulty_choice = 'M'
                else:
                    difficulty_choice = 'H'
                if stockfish and stockfish.ready:
                    stockfish.apply_profile(DIFFICULTY_PROFILES.get(difficulty_choice, DIFFICULTY_PROFILES['M']))
                if prev != difficulty_choice:
                    label = {'E':'Easy','M':'Medium','H':'Hard'}[difficulty_choice]
                    print(f"Difficulty set to {label}")
            elif BOARD_X_OFFSET <= raw_x < BOARD_X_OFFSET + BOARD_W and 0 <= raw_y < BOARD_H:
                x_coord = (raw_x - BOARD_X_OFFSET) // CELL
                y_coord = raw_y // CELL
                click_coords = (x_coord, y_coord)


                
                if turn_step <= 1:
                    if click_coords in white_locations:
                        selection = white_locations.index(click_coords)
                        if turn_step == 0: turn_step = 1
                    elif click_coords in valid_moves and selection != 100:
                        start_pos = white_locations[selection]
                        piece = white_pieces[selection]
                        is_capture = click_coords in black_locations
                        is_en_passant = False
                        
                        # Check for en passant capture
                        if piece == 'pawn' and click_coords == en_passant_target and en_passant_target is not None:
                            is_en_passant = True
                            is_capture = True
                            # Remove the captured pawn (it's one rank behind the target square)
                            captured_pawn_loc = (click_coords[0], click_coords[1] + 1)
                            if captured_pawn_loc in black_locations:
                                b_idx = black_locations.index(captured_pawn_loc)
                                captured_pieces_white.append(black_pieces.pop(b_idx))
                                black_locations.pop(b_idx)
                        
                        # Animate the move
                        animate_move(start_pos, click_coords, piece, 'white', selection)
                        
                        white_locations[selection] = click_coords
                        
                        # Clear selection and valid moves after animation completes
                        selection = 100
                        valid_moves = []

                        # Update halfmove clock (reset on pawn move or capture)
                        if piece == 'pawn' or is_capture:
                            halfmove_clock = 0
                        else:
                            halfmove_clock += 1

                        # Handle castling for white
                        if piece == 'king':
                            white_castle_state['king'] = True
                            # Handle kingside castle
                            if start_pos == (4, 7) and click_coords == (6, 7):
                                # Find and move kingside rook
                                for i, (p, loc) in enumerate(zip(white_pieces, white_locations)):
                                    if p == 'rook' and loc == (7, 7):
                                        white_locations[i] = (5, 7)
                                        move_history.append('O-O')
                                        break
                            # Handle queenside castle
                            elif start_pos == (4, 7) and click_coords == (2, 7):
                                # Find and move queenside rook
                                for i, (p, loc) in enumerate(zip(white_pieces, white_locations)):
                                    if p == 'rook' and loc == (0, 7):
                                        white_locations[i] = (3, 7)
                                        move_history.append('O-O-O')
                                        break
                        # Track rook movement for castling
                        elif piece == 'rook':
                            if start_pos == (0, 7):
                                white_castle_state['queenside_rook'] = True
                            elif start_pos == (7, 7):
                                white_castle_state['kingside_rook'] = True

                        # Set en passant target if pawn moved two squares
                        if piece == 'pawn' and abs(click_coords[1] - start_pos[1]) == 2:
                            en_passant_target = (start_pos[0], start_pos[1] - 1)
                        else:
                            en_passant_target = None

                        # Handle regular capture and move notation
                        if is_capture and not is_en_passant:
                            b_idx = black_locations.index(click_coords)
                            captured_pieces_white.append(black_pieces.pop(b_idx))
                            if captured_pieces_white[-1] == 'king': winner = 'white'
                            black_locations.pop(b_idx)
                            move_history.append(get_notation(start_pos, click_coords, piece, is_capture))
                        elif is_en_passant:
                            move_history.append(get_notation(start_pos, click_coords, piece, is_capture))
                        else:
                            # If this was a king castling move we already recorded O-O / O-O-O above.
                            if not (piece == 'king' and abs(click_coords[0] - start_pos[0]) == 2):
                                # Regular non-capture move
                                move_history.append(get_notation(start_pos, click_coords, piece, is_capture))
                        
                        # Start the timer after the first move is completed
                        if not timer_started:
                            pygame.time.set_timer(pygame.USEREVENT, 1000)
                            timer_started = True
                        
                        # Check for pawn promotion
                        if piece == 'pawn' and click_coords[1] == 0:
                            promotion_pending = True
                            promotion_color = 'white'
                            promotion_index = selection
                            promotion_location = click_coords
                        else:
                            # Add UCI move to history
                            uci_moves.append(coords_to_uci(start_pos, click_coords))
                            
                            turn_step, selection = 2, 100
                            black_options = check_options(black_pieces, black_locations, 'black')
                            white_options = check_options(white_pieces, white_locations, 'white')
                            
                            # Add position to history for repetition detection
                            position_history.append(get_position_hash())
                            
                            # Check for draws and checkmate
                            if halfmove_clock >= 100:
                                winner = 'draw'
                                game_over = True
                            elif check_threefold_repetition():
                                winner = 'draw'
                                game_over = True
                            elif check_insufficient_material():
                                winner = 'draw'
                                game_over = True
                            elif check_checkmate():
                                winner = 'white'
                                game_over = True
                            elif check_stalemate():
                                winner = 'draw'
                                game_over = True
                            
                            # Let Stockfish play as black
                            if not game_over and stockfish and stockfish.ready:
                                pygame.display.flip()
                                # Get Stockfish's move
                                stockfish.set_position(uci_moves)
                                # Get a quick bestmove tuned by difficulty; selection animation will add visual thinking time
                                current_profile = DIFFICULTY_PROFILES.get(difficulty_choice, DIFFICULTY_PROFILES['M'])
                                bestmove = stockfish.get_bestmove(movetime=current_profile.get('movetime', 120))
                                
                                if bestmove and len(bestmove) >= 4:
                                    # Convert UCI to coordinates
                                    start_coords, end_coords = uci_to_coords(bestmove)
                                    
                                    # Execute black's move
                                    if start_coords in black_locations:
                                        sel_idx = black_locations.index(start_coords)
                                        piece_type = black_pieces[sel_idx]
                                        is_cap = end_coords in white_locations
                                        is_ep = False
                                        
                                        # Check for en passant
                                        if piece_type == 'pawn' and end_coords == en_passant_target and en_passant_target is not None:
                                            is_ep = True
                                            is_cap = True
                                            cap_pawn_loc = (end_coords[0], end_coords[1] - 1)
                                            if cap_pawn_loc in white_locations:
                                                w_idx = white_locations.index(cap_pawn_loc)
                                                captured_pieces_black.append(white_pieces.pop(w_idx))
                                                white_locations.pop(w_idx)
                                        
                                        # Animate Stockfish's move
                                        # Randomize "thinking" selection time between 4-8 seconds
                                        selection_ms = random.randint(2000, 8000)
                                        show_selection_animation(start_coords, 'black', selection_ms)
                                        animate_move(start_coords, end_coords, piece_type, 'black', sel_idx)
                                        
                                        black_locations[sel_idx] = end_coords
                                        
                                        # Update halfmove clock
                                        if piece_type == 'pawn' or is_cap:
                                            halfmove_clock = 0
                                        else:
                                            halfmove_clock += 1
                                        
                                        # Handle castling
                                        if piece_type == 'king':
                                            black_castle_state['king'] = True
                                            if start_coords == (4, 0) and end_coords == (6, 0):
                                                for i, (p, loc) in enumerate(zip(black_pieces, black_locations)):
                                                    if p == 'rook' and loc == (7, 0):
                                                        black_locations[i] = (5, 0)
                                                        move_history.append('O-O')
                                                        break
                                            elif start_coords == (4, 0) and end_coords == (2, 0):
                                                for i, (p, loc) in enumerate(zip(black_pieces, black_locations)):
                                                    if p == 'rook' and loc == (0, 0):
                                                        black_locations[i] = (3, 0)
                                                        move_history.append('O-O-O')
                                                        break
                                        elif piece_type == 'rook':
                                            if start_coords == (0, 0):
                                                black_castle_state['queenside_rook'] = True
                                            elif start_coords == (7, 0):
                                                black_castle_state['kingside_rook'] = True
                                        
                                        # Set en passant target
                                        if piece_type == 'pawn' and abs(end_coords[1] - start_coords[1]) == 2:
                                            en_passant_target = (start_coords[0], start_coords[1] + 1)
                                        else:
                                            en_passant_target = None
                                        
                                        # Handle captures
                                        if is_cap and not is_ep:
                                            w_idx = white_locations.index(end_coords)
                                            captured_pieces_black.append(white_pieces.pop(w_idx))
                                            if captured_pieces_black[-1] == 'king':
                                                winner = 'black'
                                            white_locations.pop(w_idx)
                                            move_history.append(get_notation(start_coords, end_coords, piece_type, is_cap))
                                        elif is_ep:
                                            move_history.append(get_notation(start_coords, end_coords, piece_type, is_cap))
                                        else:
                                            if not (piece_type == 'king' and abs(end_coords[0] - start_coords[0]) == 2):
                                                move_history.append(get_notation(start_coords, end_coords, piece_type, is_cap))
                                        
                                        # Add UCI move
                                        uci_moves.append(bestmove[:4])
                                        
                                        # Check for pawn promotion
                                        if piece_type == 'pawn' and end_coords[1] == 7:
                                            # Auto-promote to queen for Stockfish
                                            black_pieces[sel_idx] = 'queen'
                                            if len(bestmove) > 4:
                                                promo = bestmove[4]
                                                if promo == 'n': black_pieces[sel_idx] = 'knight'
                                                elif promo == 'b': black_pieces[sel_idx] = 'bishop'
                                                elif promo == 'r': black_pieces[sel_idx] = 'rook'
                                        
                                        turn_step, selection = 0, 100
                                        black_options = check_options(black_pieces, black_locations, 'black')
                                        white_options = check_options(white_pieces, white_locations, 'white')
                                        
                                        position_history.append(get_position_hash())
                                        
                                        # Check for draws and checkmate
                                        if halfmove_clock >= 100:
                                            winner = 'draw'
                                            game_over = True
                                        elif check_threefold_repetition():
                                            winner = 'draw'
                                            game_over = True
                                        elif check_insufficient_material():
                                            winner = 'draw'
                                            game_over = True
                                        elif check_checkmate():
                                            winner = 'black'
                                            game_over = True
                                        elif check_stalemate():
                                            winner = 'draw'
                                            game_over = True
                elif turn_step > 1:
                    if click_coords in black_locations:
                        selection = black_locations.index(click_coords)
                        if turn_step == 2: turn_step = 3
                    elif click_coords in valid_moves and selection != 100:
                        start_pos = black_locations[selection]
                        piece = black_pieces[selection]
                        is_capture = click_coords in white_locations
                        is_en_passant = False
                        
                        # Check for en passant capture
                        if piece == 'pawn' and click_coords == en_passant_target and en_passant_target is not None:
                            is_en_passant = True
                            is_capture = True
                            # Remove the captured pawn (it's one rank behind the target square)
                            captured_pawn_loc = (click_coords[0], click_coords[1] - 1)
                            if captured_pawn_loc in white_locations:
                                w_idx = white_locations.index(captured_pawn_loc)
                                captured_pieces_black.append(white_pieces.pop(w_idx))
                                white_locations.pop(w_idx)
                        
                        black_locations[selection] = click_coords

                        # Update halfmove clock (reset on pawn move or capture)
                        if piece == 'pawn' or is_capture:
                            halfmove_clock = 0
                        else:
                            halfmove_clock += 1
                        
                        # Handle castling for black
                        if piece == 'king':
                            black_castle_state['king'] = True
                            # Handle kingside castle
                            if start_pos == (4, 0) and click_coords == (6, 0):
                                # Find and move kingside rook
                                for i, (p, loc) in enumerate(zip(black_pieces, black_locations)):
                                    if p == 'rook' and loc == (7, 0):
                                        black_locations[i] = (5, 0)
                                        move_history.append('O-O')
                                        break
                            # Handle queenside castle
                            elif start_pos == (4, 0) and click_coords == (2, 0):
                                # Find and move queenside rook
                                for i, (p, loc) in enumerate(zip(black_pieces, black_locations)):
                                    if p == 'rook' and loc == (0, 0):
                                        black_locations[i] = (3, 0)
                                        move_history.append('O-O-O')
                                        break
                        # Track rook movement for castling
                        elif piece == 'rook':
                            if start_pos == (0, 0):
                                black_castle_state['queenside_rook'] = True
                            elif start_pos == (7, 0):
                                black_castle_state['kingside_rook'] = True

                        # Set en passant target if pawn moved two squares
                        if piece == 'pawn' and abs(click_coords[1] - start_pos[1]) == 2:
                            en_passant_target = (start_pos[0], start_pos[1] + 1)
                        else:
                            en_passant_target = None
                                
                        # Handle regular capture and move notation
                        if is_capture and not is_en_passant:
                            w_idx = white_locations.index(click_coords)
                            captured_pieces_black.append(white_pieces.pop(w_idx))
                            if captured_pieces_black[-1] == 'king': winner = 'black'
                            white_locations.pop(w_idx)
                            move_history.append(get_notation(start_pos, click_coords, piece, is_capture))
                        elif is_en_passant:
                            move_history.append(get_notation(start_pos, click_coords, piece, is_capture))
                        else:
                            # If this was a king castling move we already recorded O-O / O-O-O above.
                            if not (piece == 'king' and abs(click_coords[0] - start_pos[0]) == 2):
                                # Regular non-capture move
                                move_history.append(get_notation(start_pos, click_coords, piece, is_capture))
                        
                        # Start the timer after the first move is completed
                        if not timer_started:
                            pygame.time.set_timer(pygame.USEREVENT, 1000)
                            timer_started = True
                        
                        # Check for pawn promotion
                        if piece == 'pawn' and click_coords[1] == 7:
                            promotion_pending = True
                            promotion_color = 'black'
                            promotion_index = selection
                            promotion_location = click_coords
                        else:
                            turn_step, selection = 0, 100
                            black_options = check_options(black_pieces, black_locations, 'black')
                            white_options = check_options(white_pieces, white_locations, 'white')
                            
                            # Add position to history for repetition detection
                            position_history.append(get_position_hash())
                            
                            # Check for draws and checkmate
                            if halfmove_clock >= 100:
                                winner = 'draw'
                                game_over = True
                            elif check_threefold_repetition():
                                winner = 'draw'
                                game_over = True
                            elif check_insufficient_material():
                                winner = 'draw'
                                game_over = True
                            elif check_checkmate():
                                winner = 'black'
                                game_over = True
                            elif check_stalemate():
                                winner = 'draw'
                                game_over = True

        # Handle regular game updates
        if game_over:
            pygame.time.set_timer(pygame.USEREVENT, 0)  # Stop timer

        if event.type == pygame.KEYDOWN and game_over:
            if event.key == pygame.K_RETURN:
                game_over, winner, turn_step, selection = False, '', 0, 100
                white_pieces = ['rook', 'knight', 'bishop', 'queen', 'king', 'bishop', 'knight', 'rook','pawn', 'pawn', 'pawn', 'pawn', 'pawn', 'pawn', 'pawn', 'pawn']
                white_locations = [(0, 7), (1, 7), (2, 7), (3, 7), (4, 7), (5, 7), (6, 7), (7, 7), (0, 6), (1, 6), (2, 6), (3, 6), (4, 6), (5, 6), (6, 6), (7, 6)]
                black_pieces = ['rook', 'knight', 'bishop', 'queen', 'king', 'bishop', 'knight', 'rook', 'pawn', 'pawn', 'pawn', 'pawn', 'pawn', 'pawn', 'pawn', 'pawn']
                black_locations = [(0, 0), (1, 0), (2, 0), (3, 0), (4, 0), (5, 0), (6, 0), (7, 0), (0, 1), (1, 1), (2, 1), (3, 1), (4, 1), (5, 1), (6, 1), (7, 1)]
                captured_pieces_white, captured_pieces_black, move_history = [], [], []
                # Reset timers on new game
                white_time = 300
                black_time = 300
                timer_started = False
                pygame.time.set_timer(pygame.USEREVENT, 0)  # Stop timer until first move
                black_options = check_options(black_pieces, black_locations, 'black')
                white_options = check_options(white_pieces, white_locations, 'white')
                # Reset promotion state
                promotion_pending = False
                promotion_color = None
                promotion_index = None
                promotion_location = None
                # Reset FIDE rules state
                en_passant_target = None
                halfmove_clock = 0
                position_history = []
                uci_moves = []
                # Reset and prepare for new two-player game
                turn_step = 0
                white_options = check_options(white_pieces, white_locations, 'white')
                
    if winner != '':
        game_over = True
        draw_game_over()
    pygame.display.flip()
pygame.quit()