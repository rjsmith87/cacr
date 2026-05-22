"""Code summarization task.

Given a Python function, produce a one-sentence summary.
Scored using ROUGE-L (longest common subsequence) F1 against a reference.
"""

from typing import Any

from tasks.base import Task


def _tokenize(text: str) -> list[str]:
    """Lowercase word-level tokenization."""
    return text.lower().split()


def _lcs_length(a: list[str], b: list[str]) -> int:
    """Length of the longest common subsequence."""
    m, n = len(a), len(b)
    prev = [0] * (n + 1)
    for i in range(1, m + 1):
        curr = [0] * (n + 1)
        for j in range(1, n + 1):
            if a[i - 1] == b[j - 1]:
                curr[j] = prev[j - 1] + 1
            else:
                curr[j] = max(prev[j], curr[j - 1])
        prev = curr
    return prev[n]


def rouge_l(hypothesis: str, reference: str) -> float:
    """ROUGE-L F1 score between two strings."""
    hyp_tok = _tokenize(hypothesis)
    ref_tok = _tokenize(reference)
    if not hyp_tok or not ref_tok:
        return 0.0
    lcs = _lcs_length(hyp_tok, ref_tok)
    precision = lcs / len(hyp_tok)
    recall = lcs / len(ref_tok)
    if precision + recall == 0:
        return 0.0
    return 2 * precision * recall / (precision + recall)


EXAMPLES = [
    # ---- easy (10) ----
    {
        "complexity": "easy",
        "code": '''\
def add(a, b):
    return a + b
''',
        "reference": "Returns the arithmetic sum of two given numbers.",
    },
    {
        "complexity": "easy",
        "code": '''\
def is_empty(lst):
    return len(lst) == 0
''',
        "reference": "Checks whether a given list contains no elements.",
    },
    {
        "complexity": "easy",
        "code": '''\
def to_upper(s):
    return s.upper()
''',
        "reference": "Converts all characters in a string to uppercase.",
    },
    {
        "complexity": "easy",
        "code": '''\
def max_of_three(a, b, c):
    return max(a, b, c)
''',
        "reference": "Returns the maximum value among three given inputs.",
    },
    {
        "complexity": "easy",
        "code": '''\
def square(n):
    return n * n
''',
        "reference": "Returns the square of a given number by multiplication.",
    },
    {
        "complexity": "easy",
        "code": '''\
def greet(name):
    return f"Hello, {name}!"
''',
        "reference": "Returns a greeting string for the given name.",
    },
    {
        "complexity": "easy",
        "code": '''\
def is_even(n):
    return n % 2 == 0
''',
        "reference": "Checks whether a given integer is an even number.",
    },
    {
        "complexity": "easy",
        "code": '''\
def first_element(lst):
    return lst[0]
''',
        "reference": "Returns the first element of a given list.",
    },
    {
        "complexity": "easy",
        "code": '''\
def reverse_string(s):
    return s[::-1]
''',
        "reference": "Returns a new string with characters in reverse order.",
    },
    {
        "complexity": "easy",
        "code": '''\
def absolute(n):
    return n if n >= 0 else -n
''',
        "reference": "Returns the absolute value of a given number.",
    },
    # ---- medium (10) ----
    {
        "complexity": "medium",
        "code": '''\
def fibonacci(n):
    if n <= 1:
        return n
    a, b = 0, 1
    for _ in range(2, n + 1):
        a, b = b, a + b
    return b
''',
        "reference": "Computes the nth Fibonacci number using an iterative approach.",
    },
    {
        "complexity": "medium",
        "code": '''\
def flatten(nested):
    result = []
    for item in nested:
        if isinstance(item, list):
            result.extend(flatten(item))
        else:
            result.append(item)
    return result
''',
        "reference": "Recursively flattens a nested list into a single list.",
    },
    {
        "complexity": "medium",
        "code": '''\
def memoize(func):
    cache = {}
    def wrapper(*args):
        if args not in cache:
            cache[args] = func(*args)
        return cache[args]
    return wrapper
''',
        "reference": "Decorator that caches function results based on arguments.",
    },
    {
        "complexity": "medium",
        "code": '''\
def binary_search(arr, target):
    lo, hi = 0, len(arr) - 1
    while lo <= hi:
        mid = (lo + hi) // 2
        if arr[mid] == target:
            return mid
        elif arr[mid] < target:
            lo = mid + 1
        else:
            hi = mid - 1
    return -1
''',
        "reference": "Performs binary search on a sorted list and returns the index.",
    },
    {
        "complexity": "medium",
        "code": '''\
def merge_sort(lst):
    if len(lst) <= 1:
        return lst
    mid = len(lst) // 2
    left = merge_sort(lst[:mid])
    right = merge_sort(lst[mid:])
    merged = []
    i = j = 0
    while i < len(left) and j < len(right):
        if left[i] <= right[j]:
            merged.append(left[i])
            i += 1
        else:
            merged.append(right[j])
            j += 1
    merged.extend(left[i:])
    merged.extend(right[j:])
    return merged
''',
        "reference": "Sorts a list using the merge sort algorithm.",
    },
    {
        "complexity": "medium",
        "code": '''\
def chunk(lst, size):
    return [lst[i:i + size] for i in range(0, len(lst), size)]
''',
        "reference": "Splits a list into chunks of a given size.",
    },
    {
        "complexity": "medium",
        "code": '''\
def unique(lst):
    seen = set()
    result = []
    for item in lst:
        if item not in seen:
            seen.add(item)
            result.append(item)
    return result
''',
        "reference": "Returns a list with duplicates removed preserving order.",
    },
    {
        "complexity": "medium",
        "code": '''\
def transpose(matrix):
    if not matrix:
        return []
    rows, cols = len(matrix), len(matrix[0])
    result = []
    for c in range(cols):
        row = []
        for r in range(rows):
            row.append(matrix[r][c])
        result.append(row)
    return result
''',
        "reference": "Transposes a two-dimensional matrix swapping rows and columns.",
    },
    {
        "complexity": "medium",
        "code": '''\
def count_words(text):
    counts = {}
    for word in text.lower().split():
        word = word.strip(".,!?;:")
        counts[word] = counts.get(word, 0) + 1
    return counts
''',
        "reference": "Counts the frequency of each word in a text string.",
    },
    {
        "complexity": "medium",
        "code": '''\
def is_palindrome(s):
    cleaned = ''.join(c.lower() for c in s if c.isalnum())
    left, right = 0, len(cleaned) - 1
    while left < right:
        if cleaned[left] != cleaned[right]:
            return False
        left += 1
        right -= 1
    return True
''',
        "reference": "Checks whether a string is a palindrome ignoring case and punctuation.",
    },
    # ---- hard (10) ----
    {
        "complexity": "hard",
        "code": '''\
class RB:
    def __init__(self, cap):
        self._b = [None] * cap
        self._h = 0
        self._t = 0
        self._n = 0
        self._c = cap

    def push(self, v):
        if self._n == self._c:
            raise OverflowError
        self._b[self._t] = v
        self._t = (self._t + 1) % self._c
        self._n += 1

    def pop(self):
        if self._n == 0:
            raise IndexError
        v = self._b[self._h]
        self._h = (self._h + 1) % self._c
        self._n -= 1
        return v
''',
        "reference": "Implements a fixed-capacity circular ring buffer with push and pop operations.",
    },
    {
        "complexity": "hard",
        "code": '''\
def par(tks):
    stk = []
    for t in tks:
        if t == "(":
            stk.append([])
        elif t == ")":
            inner = stk.pop()
            if stk:
                stk[-1].append(inner)
            else:
                return inner
        else:
            if stk:
                stk[-1].append(t)
    return stk[0] if stk else []
''',
        "reference": "Parses a flat list of tokens with parentheses into a nested structure.",
    },
    {
        "complexity": "hard",
        "code": '''\
def crc32(data: bytes) -> int:
    crc = 0xFFFFFFFF
    for byte in data:
        crc ^= byte
        for _ in range(8):
            if crc & 1:
                crc = (crc >> 1) ^ 0xEDB88320
            else:
                crc >>= 1
    return crc ^ 0xFFFFFFFF
''',
        "reference": "Computes a CRC-32 checksum for a bytes object using the standard polynomial.",
    },
    {
        "complexity": "hard",
        "code": '''\
def dtw(s, t):
    n, m = len(s), len(t)
    dp = [[float("inf")] * (m + 1) for _ in range(n + 1)]
    dp[0][0] = 0
    for i in range(1, n + 1):
        for j in range(1, m + 1):
            cost = abs(s[i-1] - t[j-1])
            dp[i][j] = cost + min(dp[i-1][j], dp[i][j-1], dp[i-1][j-1])
    return dp[n][m]
''',
        "reference": "Computes the dynamic time warping distance between two numeric sequences.",
    },
    {
        "complexity": "hard",
        "code": '''\
def topo(g):
    v = set()
    stk = []
    def _d(n):
        v.add(n)
        for nb in g.get(n, []):
            if nb not in v:
                _d(nb)
        stk.append(n)
    for n in g:
        if n not in v:
            _d(n)
    return stk[::-1]
''',
        "reference": "Performs topological sort on a directed acyclic graph using depth-first search.",
    },
    {
        "complexity": "hard",
        "code": '''\
def lru(cap):
    from collections import OrderedDict
    c = OrderedDict()
    def get(k):
        if k not in c:
            return -1
        c.move_to_end(k)
        return c[k]
    def put(k, v):
        if k in c:
            c.move_to_end(k)
        c[k] = v
        if len(c) > cap:
            c.popitem(last=False)
    return get, put
''',
        "reference": "Implements an LRU cache with get and put operations using ordered dict.",
    },
    {
        "complexity": "hard",
        "code": '''\
def ed(a, b):
    m, n = len(a), len(b)
    dp = [[0] * (n + 1) for _ in range(m + 1)]
    for i in range(m + 1):
        dp[i][0] = i
    for j in range(n + 1):
        dp[0][j] = j
    for i in range(1, m + 1):
        for j in range(1, n + 1):
            if a[i-1] == b[j-1]:
                dp[i][j] = dp[i-1][j-1]
            else:
                dp[i][j] = 1 + min(dp[i-1][j], dp[i][j-1], dp[i-1][j-1])
    return dp[m][n]
''',
        "reference": "Computes the edit distance between two strings using dynamic programming.",
    },
    {
        "complexity": "hard",
        "code": '''\
def dij(g, src):
    import heapq
    d = {src: 0}
    pq = [(0, src)]
    vis = set()
    while pq:
        cd, u = heapq.heappop(pq)
        if u in vis:
            continue
        vis.add(u)
        for v, w in g.get(u, []):
            nd = cd + w
            if nd < d.get(v, float('inf')):
                d[v] = nd
                heapq.heappush(pq, (nd, v))
    return d
''',
        "reference": "Finds shortest paths from a source node using Dijkstra's algorithm.",
    },
    {
        "complexity": "hard",
        "code": '''\
def ks(W, wt, vl):
    n = len(wt)
    dp = [[0] * (W + 1) for _ in range(n + 1)]
    for i in range(1, n + 1):
        for w in range(W + 1):
            if wt[i-1] <= w:
                dp[i][w] = max(dp[i-1][w], dp[i-1][w - wt[i-1]] + vl[i-1])
            else:
                dp[i][w] = dp[i-1][w]
    return dp[n][W]
''',
        "reference": "Solves the 0-1 knapsack problem using dynamic programming.",
    },
    {
        "complexity": "hard",
        "code": '''\
def conv(sg, k):
    ks = len(k)
    n = len(sg)
    out = [0.0] * n
    hk = ks // 2
    for i in range(n):
        acc = 0.0
        for j in range(ks):
            idx = i - hk + j
            if 0 <= idx < n:
                acc += sg[idx] * k[j]
        out[i] = acc
    return out
''',
        "reference": "Applies a one-dimensional convolution of a signal with a kernel.",
    },

    # === expanded battery (examples 31-100) ===
    # Added 2026-05-22 — real functions + their authors' docstrings,
    # harvested from GitHub repos created after 2025-01-01 to limit
    # training-data contamination (scripts/import_docstrings.py).
    # Each entry carries its repo, function and repo_created_date.

    # code_summarization | quantmew/ripperdoc:ripperdoc/cli/remote_control/bridge_status.py:set_session_title
    # repo_created_date: 2025-11-30 | real docstring, easy
    {
        "complexity": "easy",
        "code": '''\
def set_session_title(self, session_id: str, title: str) -> None:
        """Set a session's display title."""
        self._session_title = title
''',
        "reference": "Set a session's display title.",
    },

    # code_summarization | quantmew/ripperdoc:ripperdoc/cli/remote_control/bridge_status.py:add_session
    # repo_created_date: 2025-11-30 | real docstring, easy
    {
        "complexity": "easy",
        "code": '''\
def add_session(self, session_id: str, url: str) -> None:
        """Register a new session for multi-session display."""
        self._active_sessions += 1
''',
        "reference": 'Register a new session for multi-session display.',
    },

    # code_summarization | quantmew/ripperdoc:ripperdoc/cli/remote_control/bridge_status.py:toggle_qr
    # repo_created_date: 2025-11-30 | real docstring, easy
    {
        "complexity": "easy",
        "code": '''\
def toggle_qr(self) -> None:
        """Toggle QR code visibility and re-render."""
        self._show_qr = not self._show_qr
        if self._show_qr and self._connect_url:
            self._print_qr(self._connect_url)
        else:
            console.print("[dim]QR code hidden[/dim]")
''',
        "reference": 'Toggle QR code visibility and re-render.',
    },

    # code_summarization | PlatformNetwork/platform:src/platform_network/db/repositories.py:add
    # repo_created_date: 2025-04-26 | real docstring, easy
    {
        "complexity": "easy",
        "code": '''\
async def add(self, challenge: Challenge) -> Challenge:
        """Add a challenge to the current unit of work."""

        self._session.add(challenge)
        await self._session.flush()
        return challenge
''',
        "reference": 'Add a challenge to the current unit of work.',
    },

    # code_summarization | tteon/seocho:examples/demos/common/neo4j_trace_logger.py:log_handoff
    # repo_created_date: 2025-08-08 | real docstring, easy
    {
        "complexity": "easy",
        "code": '''\
def log_handoff(self, trace_id, from_agent, to_agent, reason="Handoff"):
        """
        Convenience method to log a handoff step.
        """
        content = f"Handing off control from {from_agent} to {to_agent}"
        return self.log_step(trace_id, from_agent, "HANDOFF", content, 
                            metadata={"to_agent": to_agent, "reason": reason})
''',
        "reference": 'Convenience method to log a handoff step.',
    },

    # code_summarization | posit-dev/querychat:pkg-py/src/querychat/_querychat_base.py:data_source
    # repo_created_date: 2025-03-13 | real docstring, easy
    {
        "complexity": "easy",
        "code": '''\
def data_source(self, value: IntoFrame | sqlalchemy.Engine) -> None:
        """Set the data source, normalizing and rebuilding system prompt."""
        self._data_source = normalize_data_source(value, self._table_name)
        self._build_system_prompt()
''',
        "reference": 'Set the data source, normalizing and rebuilding system prompt.',
    },

    # code_summarization | quantmew/ripperdoc:ripperdoc/cli/remote_control/bridge_status.py:remove_session
    # repo_created_date: 2025-11-30 | real docstring, easy
    {
        "complexity": "easy",
        "code": '''\
def remove_session(self, session_id: str) -> None:
        """Remove a session from the display."""
        self._active_sessions = max(0, self._active_sessions - 1)
''',
        "reference": 'Remove a session from the display.',
    },

    # code_summarization | PlatformNetwork/platform:src/platform_network/db/migrations.py:upgrade
    # repo_created_date: 2025-04-26 | real docstring, easy
    {
        "complexity": "easy",
        "code": '''\
def upgrade(
    config_path: str | Path, database_url: str | None = None, revision: str = "head"
) -> None:
    """Upgrade the master database schema to the requested Alembic revision."""

    command.upgrade(alembic_config(config_path, database_url), revision)
''',
        "reference": 'Upgrade the master database schema to the requested Alembic revision.',
    },

    # code_summarization | quantmew/ripperdoc:ripperdoc/cli/remote_control/flush_gate.py:start
    # repo_created_date: 2025-11-30 | real docstring, easy
    {
        "complexity": "easy",
        "code": '''\
def start(self) -> None:
        """Mark flush as in-progress. enqueue() will start queuing items."""
        self._active = True
''',
        "reference": 'Mark flush as in-progress. enqueue() will start queuing items.',
    },

    # code_summarization | quantmew/ripperdoc:ripperdoc/cli/remote_control/bridge_pointer.py:get_bridge_pointer_path
    # repo_created_date: 2025-11-30 | real docstring, easy
    {
        "complexity": "easy",
        "code": '''\
def get_bridge_pointer_path(dir_path: str) -> Path:
    """Return the path to the bridge pointer file for a working directory."""
    return _get_projects_dir() / _sanitize_path(os.path.abspath(dir_path)) / "bridge-pointer.json"
''',
        "reference": 'Return the path to the bridge pointer file for a working directory.',
    },

    # code_summarization | quantmew/ripperdoc:ripperdoc/cli/remote_control/flush_gate.py:deactivate
    # repo_created_date: 2025-11-30 | real docstring, easy
    {
        "complexity": "easy",
        "code": '''\
def deactivate(self) -> None:
        """Clear the active flag without dropping queued items.

        Used when the transport is replaced -- the new transport's
        flush will drain the pending items.
        """
        self._active = False
''',
        "reference": 'Clear the active flag without dropping queued items.',
    },

    # code_summarization | quantmew/ripperdoc:ripperdoc/cli/remote_control/bridge_status.py:update_reconnecting_status
    # repo_created_date: 2025-11-30 | real docstring, easy
    {
        "complexity": "easy",
        "code": '''\
def update_reconnecting_status(self, delay_str: str, elapsed_str: str) -> None:
        """Show reconnecting status."""
        self._status_state = "reconnecting"
        console.print(f"[yellow]Reconnecting... ({elapsed_str}, next retry in {delay_str})[/yellow]")
''',
        "reference": 'Show reconnecting status.',
    },

    # code_summarization | PlatformNetwork/platform:src/platform_network/db/repositories.py:list_active
    # repo_created_date: 2025-04-26 | real docstring, easy
    {
        "complexity": "easy",
        "code": '''\
async def list_active(self) -> Sequence[Challenge]:
        """List active challenges for registry and aggregation flows."""

        return await self.list(status=ChallengeStatus.ACTIVE)
''',
        "reference": 'List active challenges for registry and aggregation flows.',
    },

    # code_summarization | tiptop-robot/tiptop:tiptop/perception/gemini.py:load_prompt
    # repo_created_date: 2026-02-18 | real docstring, easy
    {
        "complexity": "easy",
        "code": '''\
def load_prompt(prompt_name: str) -> str:
    """Load a prompt template from the prompts directory."""
    return (_PROMPTS_DIR / f"{prompt_name}.txt").read_text().strip()
''',
        "reference": 'Load a prompt template from the prompts directory.',
    },

    # code_summarization | posit-dev/querychat:pkg-py/src/querychat/_dash.py:store_id
    # repo_created_date: 2025-03-13 | real docstring, easy
    {
        "complexity": "easy",
        "code": '''\
def store_id(self) -> str:
        """
        Get the dcc.Store component ID for callback wiring.

        Use this in @app.callback Input/Output to react to state changes.
        """
        return self._ids.store
''',
        "reference": 'Get the dcc.Store component ID for callback wiring.',
    },

    # code_summarization | jinwandalaohu66/PythonIDE-iOS:script_library/scripts/basic/cipilot_mobvhfz8.py:set_notification_handler
    # repo_created_date: 2026-02-24 | real docstring, easy
    {
        "complexity": "easy",
        "code": '''\
def set_notification_handler(self, handler: Callable[[str, dict], None]):
        """Set handler for incoming notifications from server"""
        self.notification_handler = handler
''',
        "reference": 'Set handler for incoming notifications from server',
    },

    # code_summarization | PlatformNetwork/platform:src/platform_network/db/migrations.py:downgrade
    # repo_created_date: 2025-04-26 | real docstring, easy
    {
        "complexity": "easy",
        "code": '''\
def downgrade(
    config_path: str | Path, database_url: str | None = None, revision: str = "-1"
) -> None:
    """Downgrade the master database schema to the requested Alembic revision."""

    command.downgrade(alembic_config(config_path, database_url), revision)
''',
        "reference": 'Downgrade the master database schema to the requested Alembic revision.',
    },

    # code_summarization | quantmew/ripperdoc:ripperdoc/cli/remote_control/bridge_status.py:update_session_activity
    # repo_created_date: 2025-11-30 | real docstring, easy
    {
        "complexity": "easy",
        "code": '''\
def update_session_activity(self, session_id: str, activity: BridgeActivity) -> None:
        """Update the per-session activity summary."""
        self._session_activity = activity.summary
        self._last_tool_time = time.time()
''',
        "reference": 'Update the per-session activity summary.',
    },

    # code_summarization | quantmew/ripperdoc:ripperdoc/cli/remote_control/utils.py:format_iso_from_epoch
    # repo_created_date: 2025-11-30 | real docstring, easy
    {
        "complexity": "easy",
        "code": '''\
def format_iso_from_epoch(epoch_sec: int) -> str:
    """Best-effort ISO timestamp formatter for logs."""
    try:
        return datetime.fromtimestamp(epoch_sec).isoformat()
    except Exception:
        return str(epoch_sec)
''',
        "reference": 'Best-effort ISO timestamp formatter for logs.',
    },

    # code_summarization | tiptop-robot/tiptop:tiptop/motion_planning.py:go_to_capture
    # repo_created_date: 2026-02-18 | real docstring, easy
    {
        "complexity": "easy",
        "code": '''\
def go_to_capture(time_dilation_factor: float, motion_gen: MotionGen | None = None) -> None:
    """Go to capture configuration"""
    cfg = tiptop_cfg()
    go_to_q(q_target=list(cfg.robot.q_capture), time_dilation_factor=time_dilation_factor, motion_gen=motion_gen)
''',
        "reference": 'Go to capture configuration',
    },

    # code_summarization | posit-dev/querychat:pkg-py/src/querychat/_querychat_base.py:generate_greeting
    # repo_created_date: 2025-03-13 | real docstring, easy
    {
        "complexity": "easy",
        "code": '''\
def generate_greeting(self, *, echo: Literal["none", "output"] = "none") -> str:
        """Generate a welcome greeting for the chat."""
        self._require_data_source("generate_greeting")
        chat = create_client(self._client_spec)
        if self._system_prompt is not None:
            chat.system_prompt = self._system_prompt.render(self.tools)
        return str(chat.chat(GREETING_PROMPT, echo=echo))
''',
        "reference": 'Generate a welcome greeting for the chat.',
    },

    # code_summarization | quantmew/ripperdoc:ripperdoc/cli/remote_control/bridge_pointer.py:refresh_bridge_pointer
    # repo_created_date: 2025-11-30 | real docstring, easy
    {
        "complexity": "easy",
        "code": '''\
def refresh_bridge_pointer(dir_path: str, pointer: BridgePointer) -> None:
    """Re-write the pointer to bump mtime (staleness refresh)."""
    write_bridge_pointer(dir_path, pointer)
''',
        "reference": 'Re-write the pointer to bump mtime (staleness refresh).',
    },

    # code_summarization | quantmew/ripperdoc:ripperdoc/cli/remote_control/utils.py:validate_identifier
    # repo_created_date: 2025-11-30 | real docstring, easy
    {
        "complexity": "easy",
        "code": '''\
def validate_identifier(value: str, name: str) -> str:
    """Validate identifier shape against bridge-safe character rules."""
    candidate = (value or "").strip()
    if not candidate or not IDENTIFIER_RE.match(candidate):
        raise ValueError(f"Invalid {name}: contains unsafe characters")
    return candidate
''',
        "reference": 'Validate identifier shape against bridge-safe character rules.',
    },

    # code_summarization | posit-dev/querychat:pkg-py/src/querychat/_querychat_base.py:create_client
    # repo_created_date: 2025-03-13 | real docstring, medium
    {
        "complexity": "medium",
        "code": '''\
def create_client(client: str | chatlas.Chat | None) -> chatlas.Chat:
    """Resolve a client spec into a fresh Chat with no conversation history."""
    if client is None:
        client = os.getenv("QUERYCHAT_CLIENT", None)

    if client is None:
        client = "openai"

    if isinstance(client, chatlas.Chat):
        chat = copy.deepcopy(client)
    else:
        chat = chatlas.ChatAuto(provider_model=client)

    chat.set_turns([])
    return chat
''',
        "reference": 'Resolve a client spec into a fresh Chat with no conversation history.',
    },

    # code_summarization | quantmew/ripperdoc:ripperdoc/cli/remote_control/direct_connect.py:send_message
    # repo_created_date: 2025-11-30 | real docstring, medium
    {
        "complexity": "medium",
        "code": '''\
def send_message(self, content: dict[str, Any]) -> bool:
        """Send a user message to the direct-connect session."""
        if self._ws is None:
            return False
        try:
            message = json.dumps({
                "type": "user",
                "message": {"role": "user", "content": content},
                "parent_tool_use_id": None,
                "session_id": "",
            })
            self._ws.send(message)
            return True
        except Exception:  # noqa: BLE001
            return False
''',
        "reference": 'Send a user message to the direct-connect session.',
    },

    # code_summarization | PlatformNetwork/platform:src/platform_network/master/app_proxy.py:is_blocked_proxy_path
    # repo_created_date: 2025-04-26 | real docstring, medium
    {
        "complexity": "medium",
        "code": '''\
def is_blocked_proxy_path(path: str) -> bool:
    """Return whether a public proxy path targets a private challenge route."""

    normalized = normpath(f"/{path.lstrip('/')}")
    return (
        normalized in BLOCKED_EXACT_PATHS
        or normalized == "/internal"
        or normalized.startswith("/internal/")
    )
''',
        "reference": 'Return whether a public proxy path targets a private challenge route.',
    },

    # code_summarization | PlatformNetwork/platform:alembic/env.py:do_run_migrations
    # repo_created_date: 2025-04-26 | real docstring, medium
    {
        "complexity": "medium",
        "code": '''\
def do_run_migrations(connection: Connection) -> None:
    """Run migrations with an established sync connection."""

    context.configure(
        connection=connection,
        target_metadata=target_metadata,
        compare_type=True,
        compare_server_default=True,
        render_as_batch=connection.dialect.name == "sqlite",
    )

    with context.begin_transaction():
        context.run_migrations()
''',
        "reference": 'Run migrations with an established sync connection.',
    },

    # code_summarization | dddabtc/winremote-mcp:src/winremote/oauth.py:validate_oauth_token
    # repo_created_date: 2026-02-08 | real docstring, medium
    {
        "complexity": "medium",
        "code": '''\
def validate_oauth_token(store: OAuthStore, token: str) -> bool:
    """Return True if the token is a valid, non-expired OAuth access token."""
    at = store.tokens.get(token)
    if at is None:
        return False
    if time.time() > at.expires_at:
        del store.tokens[token]
        return False
    return True
''',
        "reference": 'Return True if the token is a valid, non-expired OAuth access token.',
    },

    # code_summarization | posit-dev/querychat:pkg-py/src/querychat/_querychat_core.py:initialize_greeting_if_preset
    # repo_created_date: 2025-03-13 | real docstring, medium
    {
        "complexity": "medium",
        "code": '''\
def initialize_greeting_if_preset(self) -> bool:
        """
        Initialize greeting if preset or already exists.

        Returns True if initialized, False if streaming is needed.
        """
        if self.get_display_messages():
            return True
        if self.greeting:
            self.set_greeting(self.greeting)
            return True
        return False
''',
        "reference": 'Initialize greeting if preset or already exists.',
    },

    # code_summarization | tiptop-robot/tiptop:tiptop/config/__init__.py:load_calibration
    # repo_created_date: 2026-02-18 | real docstring, medium
    {
        "complexity": "medium",
        "code": '''\
def load_calibration(cam_key: str) -> Float[np.ndarray, "4 4"]:
    """Load camera calibration 4x4 transform for a given camera serial."""
    calibration_dict = load_calibration_info()
    if cam_key not in calibration_dict:
        raise ValueError(f"{cam_key} not found in {calib_info_path}")

    pose_vec = calibration_dict[cam_key]["pose"]
    xyz, rpy = pose_vec[:3], pose_vec[3:]
    cam2frame = np.eye(4)
    cam2frame[:3, :3] = Rotation.from_euler("xyz", rpy).as_matrix()
    cam2frame[:3, 3] = xyz
    return cam2frame
''',
        "reference": 'Load camera calibration 4x4 transform for a given camera serial.',
    },

    # code_summarization | tiptop-robot/tiptop:tiptop/config/__init__.py:tiptop_cfg
    # repo_created_date: 2026-02-18 | real docstring, medium
    {
        "complexity": "medium",
        "code": '''\
def tiptop_cfg(force_reload: bool = False) -> DictConfig:
    """Load TiPToP config from file."""
    global _cached_cfg
    if _cached_cfg is None or force_reload:
        _cached_cfg = OmegaConf.load(tiptop_config_path)
        # Merge CLI overrides from sys.argv
        cli = OmegaConf.from_cli()
        _cached_cfg = OmegaConf.merge(_cached_cfg, cli)
    return _cached_cfg
''',
        "reference": 'Load TiPToP config from file.',
    },

    # code_summarization | dddabtc/winremote-mcp:src/winremote/config.py:discover_config_path
    # repo_created_date: 2026-02-08 | real docstring, medium
    {
        "complexity": "medium",
        "code": '''\
def discover_config_path(explicit_path: str | None) -> Path | None:
    """Find config path using precedence: explicit > cwd > ~/.config."""
    if explicit_path:
        path = Path(explicit_path).expanduser()
        return path

    cwd_path = Path.cwd() / "winremote.toml"
    if cwd_path.exists():
        return cwd_path

    user_path = Path("~/.config/winremote/winremote.toml").expanduser()
    if user_path.exists():
        return user_path
    return None
''',
        "reference": 'Find config path using precedence: explicit > cwd > ~/.config.',
    },

    # code_summarization | tiptop-robot/tiptop:tiptop/perception/cameras/__init__.py:get_external_camera
    # repo_created_date: 2026-02-18 | real docstring, medium
    {
        "complexity": "medium",
        "code": '''\
def get_external_camera() -> Camera:
    """Get the external camera by serial number."""
    cfg = tiptop_cfg()
    cam_cfg = cfg.cameras.external
    cam_type = cam_cfg.type
    if cam_type == "zed":
        return _get_zed_camera(cam_cfg)
    elif cam_type == "realsense":
        return RealsenseCamera(str(cam_cfg.serial))
    else:
        raise ValueError(f"Unknown camera type: {cam_type}")
''',
        "reference": 'Get the external camera by serial number.',
    },

    # code_summarization | quantmew/ripperdoc:ripperdoc/cli/remote_control/api.py:reconnect_session
    # repo_created_date: 2025-11-30 | real docstring, medium
    {
        "complexity": "medium",
        "code": '''\
def reconnect_session(
        self,
        environment_id: str,
        session_id: str,
    ) -> None:
        """Force-stop stale worker instances and re-queue a session on an environment."""
        safe_env = quote(validate_identifier(environment_id, "environmentId"), safe="")
        status, data = self._request_json_with_refresh(
            "POST",
            f"/v1/environments/{safe_env}/bridge/reconnect",
            payload={"session_id": session_id},
            timeout_sec=10.0,
            operation_name="ReconnectSession",
        )
        self._raise_for_status(status, data, "ReconnectSession")
''',
        "reference": 'Force-stop stale worker instances and re-queue a session on an environment.',
    },

    # code_summarization | PlatformNetwork/platform:alembic/env.py:run_async_migrations
    # repo_created_date: 2025-04-26 | real docstring, medium
    {
        "complexity": "medium",
        "code": '''\
async def run_async_migrations() -> None:
    """Create an async engine and run migrations."""

    configuration = config.get_section(config.config_ini_section, {})
    configuration["sqlalchemy.url"] = _database_url()
    connectable = async_engine_from_config(
        configuration,
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    async with connectable.connect() as connection:
        await connection.run_sync(do_run_migrations)

    await connectable.dispose()
''',
        "reference": 'Create an async engine and run migrations.',
    },

    # code_summarization | posit-dev/querychat:pkg-py/src/querychat/_querychat_core.py:title
    # repo_created_date: 2025-03-13 | real docstring, medium
    {
        "complexity": "medium",
        "code": '''\
def title(self, state: AppStateDict | None) -> str | None:
        """
        Get the current query title from state.

        Parameters
        ----------
        state
            The state dictionary from a framework callback.

        Returns
        -------
        :
            A short description of the current filter, or None if showing full dataset.

        """
        return state.get("title") if state else None
''',
        "reference": 'Get the current query title from state.',
    },

    # code_summarization | jinwandalaohu66/PythonIDE-iOS:script_library/scripts/basic/cipilot_mobvhfz8.py:start
    # repo_created_date: 2026-02-24 | real docstring, medium
    {
        "complexity": "medium",
        "code": '''\
def start(self, loop: asyncio.AbstractEventLoop | None = None):
        """Start listening for messages in background thread"""
        if not self._running:
            self._running = True
            # Always use the provided loop or get the running loop
            self._loop = loop or asyncio.get_running_loop()
            self._read_thread = threading.Thread(target=self._read_loop, daemon=True)
            self._read_thread.start()
            # Start stderr reader thread if process has stderr
            if hasattr(self.process, "stderr") and self.process.stderr:
                self._stderr_thread = threading.Thread(target=self._stderr_loop, daemon=True)
                self._stderr_thread.start()
''',
        "reference": 'Start listening for messages in background thread',
    },

    # code_summarization | dddabtc/winremote-mcp:src/winremote/desktop.py:launch_app
    # repo_created_date: 2026-02-08 | real docstring, medium
    {
        "complexity": "medium",
        "code": '''\
def launch_app(name: str, args: str = "") -> str:
    """Launch application via PowerShell Start-Process."""
    import subprocess

    try:
        safe_name = name.replace("'", "''")
        cmd = f"Start-Process '{safe_name}'"
        if args:
            safe_args = args.replace("'", "''")
            cmd += f" -ArgumentList '{safe_args}'"
        subprocess.run(["powershell", "-NoProfile", "-Command", cmd], timeout=10, capture_output=True)
        return f"Launched {name}"
    except Exception as e:
        return f"Failed to launch {name}: {e}"
''',
        "reference": 'Launch application via PowerShell Start-Process.',
    },

    # code_summarization | posit-dev/querychat:pkg-py/src/querychat/_gradio.py:css
    # repo_created_date: 2025-03-13 | real docstring, medium
    {
        "complexity": "medium",
        "code": '''\
def css(self) -> str:
        """
        CSS styles for querychat components.

        Use this when building custom layouts with `.ui()` to enable
        suggestion click styling. Pass to `.launch(css=qc.css)`.
        """
        return SUGGESTION_CSS
''',
        "reference": 'CSS styles for querychat components.',
    },

    # code_summarization | posit-dev/querychat:pkg-py/src/querychat/_snowflake.py:execute_raw_sql
    # repo_created_date: 2025-03-13 | real docstring, medium
    {
        "complexity": "medium",
        "code": '''\
def execute_raw_sql(
    query: str,
    backend: sqlalchemy.Engine | SQLBackend,
) -> list[dict[str, Any]]:
    """Execute raw SQL and return results as list of row dicts."""
    if isinstance(backend, sqlalchemy.Engine):
        with backend.connect() as conn:
            result = conn.execute(sqlalchemy.text(query))
            keys = list(result.keys())
            return [dict(zip(keys, row, strict=False)) for row in result.fetchall()]
    else:
        with backend.raw_sql(query) as cursor:  # type: ignore[union-attr]
            columns = [desc[0] for desc in cursor.description]
            return [dict(zip(columns, row, strict=False)) for row in cursor.fetchall()]
''',
        "reference": 'Execute raw SQL and return results as list of row dicts.',
    },

    # code_summarization | quantmew/ripperdoc:ripperdoc/cli/remote_control/utils.py:build_session_ingress_ws_url
    # repo_created_date: 2025-11-30 | real docstring, medium
    {
        "complexity": "medium",
        "code": '''\
def build_session_ingress_ws_url(base_url: str, session_id: str) -> str:
    """Build session ingress websocket URL using the bridge ingress URL shape."""
    normalized = base_url.strip()
    parsed = urlparse(normalized)
    hostname = (parsed.hostname or "").strip().lower()
    localhost = hostname in {"localhost", "127.0.0.1"} or hostname.endswith(".localhost")
    ws_scheme = "ws" if localhost else "wss"
    api_version = "v2" if localhost else "v1"
    if parsed.netloc:
        domain = parsed.netloc
        path_prefix = parsed.path.strip("/")
        if path_prefix:
            domain = f"{domain}/{path_prefix}"
    else:
        domain = normalized.replace("http://", "").replace("https://", "").strip("/")
    return f"{ws_scheme}://{domain}/{api_version}/session_ingress/ws/{session_id}"
''',
        "reference": 'Build session ingress websocket URL using the bridge ingress URL shape.',
    },

    # code_summarization | quantmew/ripperdoc:ripperdoc/cli/remote_control/direct_connect.py:disconnect
    # repo_created_date: 2025-11-30 | real docstring, medium
    {
        "complexity": "medium",
        "code": '''\
def disconnect(self) -> None:
        """Disconnect from the server."""
        if self._ws is not None:
            try:
                self._ws.close()
            except Exception:
                pass
            self._ws = None
''',
        "reference": 'Disconnect from the server.',
    },

    # code_summarization | posit-dev/querychat:pkg-py/src/querychat/_querychat_core.py:sql
    # repo_created_date: 2025-03-13 | real docstring, medium
    {
        "complexity": "medium",
        "code": '''\
def sql(self, state: AppStateDict | None) -> str | None:
        """
        Get the current SQL query from state.

        Parameters
        ----------
        state
            The state dictionary from a framework callback.

        Returns
        -------
        :
            The current SQL query, or None if showing full dataset.

        """
        return state.get("sql") if state else None
''',
        "reference": 'Get the current SQL query from state.',
    },

    # code_summarization | quantmew/ripperdoc:ripperdoc/cli/remote_control/flush_gate.py:drop
    # repo_created_date: 2025-11-30 | real docstring, medium
    {
        "complexity": "medium",
        "code": '''\
def drop(self) -> int:
        """Discard all queued items (permanent transport close).

        Returns the number of items dropped.
        """
        count = len(self._pending)
        self._active = False
        self._pending = []
        return count
''',
        "reference": 'Discard all queued items (permanent transport close).',
    },

    # code_summarization | posit-dev/querychat:pkg-py/src/querychat/_querychat_core.py:format_chunk
    # repo_created_date: 2025-03-13 | real docstring, medium
    {
        "complexity": "medium",
        "code": '''\
def format_chunk(chunk: Union[str, Content]) -> str:
    """Extract displayable text from a chat chunk."""
    if isinstance(chunk, ContentToolRequest):
        # The result contains the SQL display
        return ""
    elif isinstance(chunk, ContentToolResult):
        return "\n\n" + format_tool_result(chunk) + "\n\n"
    elif isinstance(chunk, (str, Content)):
        return str(chunk)
    raise ValueError(f"Unknown chunk type: {type(chunk)}")
''',
        "reference": 'Extract displayable text from a chat chunk.',
    },

    # code_summarization | PlatformNetwork/platform:alembic/env.py:run_migrations_offline
    # repo_created_date: 2025-04-26 | real docstring, medium
    {
        "complexity": "medium",
        "code": '''\
def run_migrations_offline() -> None:
    """Run migrations without creating an engine."""

    context.configure(
        url=_database_url(),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
        compare_server_default=True,
    )

    with context.begin_transaction():
        context.run_migrations()
''',
        "reference": 'Run migrations without creating an engine.',
    },

    # code_summarization | dddabtc/winremote-mcp:src/winremote/services.py:task_create
    # repo_created_date: 2026-02-08 | real docstring, medium
    {
        "complexity": "medium",
        "code": '''\
def task_create(name: str, command: str, schedule: str) -> str:
    """Create a scheduled task using schtasks."""
    try:
        safe_name = _ps_escape(name)
        safe_command = _ps_escape(command)
        safe_schedule = _ps_escape(schedule)
        cmd = f"schtasks /Create /TN '{safe_name}' /TR '{safe_command}' /SC '{safe_schedule}' /F"
        return _ps(cmd)
    except Exception as e:
        return f"TaskCreate error: {e}"
''',
        "reference": 'Create a scheduled task using schtasks.',
    },

    # code_summarization | posit-dev/querychat:pkg-py/src/querychat/_gradio.py:update_displays
    # repo_created_date: 2025-03-13 | real docstring, hard
    {
        "complexity": "hard",
        "code": '''\
def update_displays(state_dict: AppStateDict):
                """Update SQL and data displays based on state."""
                title = state_dict.get("title") if state_dict else None
                error = state_dict.get("error") if state_dict else None

                sql_title_text = f"### {title or 'SQL Query'}"
                sql_code = (
                    state_dict.get("sql")
                    if state_dict and state_dict.get("sql")
                    else f"SELECT * FROM {table_name}"
                )

                df = self.df(state_dict)
                nw_df = as_narwhals(df)
                nrow, ncol = nw_df.shape
                native_df = nw_df.to_native()

                data_info_parts = []
                if error:
                    data_info_parts.append(f"⚠️ {error}")
                data_info_parts.append(f"*Data has {nrow} rows and {ncol} columns.*")
                data_info_text = " ".join(data_info_parts)

                return sql_title_text, sql_code, native_df, data_info_text
''',
        "reference": 'Update SQL and data displays based on state.',
    },

    # code_summarization | dddabtc/winremote-mcp:src/winremote/services.py:event_log
    # repo_created_date: 2026-02-08 | real docstring, hard
    {
        "complexity": "hard",
        "code": '''\
def event_log(log_name: str = "System", count: int = 20, level: str = "") -> str:
    """Read Windows Event Log entries."""
    try:
        count = min(max(count, 1), 1000)
        safe_log = _ps_escape(log_name)
        cmd = f"Get-WinEvent -LogName '{safe_log}' -MaxEvents {count}"
        if level:
            level_map = {
                "critical": 1,
                "error": 2,
                "warning": 3,
                "information": 4,
                "verbose": 5,
            }
            lvl_num = level_map.get(level.lower())
            if lvl_num:
                cmd = f"Get-WinEvent -FilterHashtable @{{LogName='{safe_log}';Level={lvl_num}}} -MaxEvents {count}"
        cmd += " | Format-Table TimeCreated, Id, LevelDisplayName, Message -AutoSize -Wrap"
        return _ps(cmd, timeout=30)
    except Exception as e:
        return f"EventLog error: {e}"
''',
        "reference": 'Read Windows Event Log entries.',
    },

    # code_summarization | tiptop-robot/tiptop:tiptop/motion_planning.py:build_curobo_solvers
    # repo_created_date: 2026-02-18 | real docstring, hard
    {
        "complexity": "hard",
        "code": '''\
def build_curobo_solvers(
    num_particles: int,
    num_spheres: int,
    collision_activation_distance: float = 0.0,
    include_workspace: bool = True,
) -> tuple:
    """Build and warm up the IK solver and motion generator.

    Args:
        num_particles: number of cuTAMP particles
        num_spheres: number of collision spheres for attached objects
        collision_activation_distance: distance at which collision cost activates (metres)
        include_workspace: if False, skip the real-robot workspace cuboids (e.g. for sim)

    Returns:
        Tuple of (ik_solver, motion_gen, initial_world_cfg). The WorldConfig is returned
        so callers can reset collision state between runs if needed.
    """
    cuboids = [
        *(workspace_cuboids() if include_workspace else []),
        # Placeholder table cuboid placed far away (no collision effect). cuRobo matches obstacles
        # by name when update_world() is called, so "table" must exist at solver-build time for
        # cuTAMP to later swap in the real table geometry detected via RANSAC.
        Cuboid(name="table", dims=[0.01, 0.01, 0.01], pose=[99.9, 99.9, 99.9, 1.0, 0.0, 0.0, 0.0]),
    ]
    world_cfg = WorldConfig(cuboid=cuboids)
    ik_solver = get_ik_solver(world_cfg, num_particles)
    motion_gen = get_motion_gen(
        world_cfg, collision_activation_distance=collision_activation_distance, num_spheres=num_spheres
    )
    return ik_solver, motion_gen, world_cfg
''',
        "reference": 'Build and warm up the IK solver and motion generator.',
    },

    # code_summarization | tiptop-robot/tiptop:tiptop/perception/m2t2.py:generate_grasps
    # repo_created_date: 2026-02-18 | real docstring, hard
    {
        "complexity": "hard",
        "code": '''\
def generate_grasps(
    server_url: str,
    scene_xyz: Float[np.ndarray, "n 3"],
    scene_rgb: Float[np.ndarray, "n 3"],
    grasp_threshold: float = 0.035,
    num_grasps: int = 200,
    num_points: int = 16384,
    num_runs: int = 5,
    apply_bounds: bool = True,
):
    """
    Generate grasps from point cloud using M2T2 server (synchronous version).
    Note: the coordinate frame of the grasps are in M2T2's convention.
    """
    start_time = time.perf_counter()
    payload = _build_payload(scene_xyz, scene_rgb, grasp_threshold, num_points, num_runs, apply_bounds)
    endpoint = os.path.join(server_url.rstrip("/"), "predict")

    _log.debug(f"Sending inference request to M2T2 server at {endpoint}")
    response = requests.post(endpoint, json=payload, timeout=500)
    result = response.json()

    outputs = _process_m2t2_response(result, num_grasps)
    duration = time.perf_counter() - start_time
    _log.info(f"M2T2 inference time={duration:.2f}s")
    return outputs
''',
        "reference": "Generate grasps from point cloud using M2T2 server (synchronous version). Note: the coordinate frame of the grasps are in M2T2's convention.",
    },

    # code_summarization | quantmew/ripperdoc:ripperdoc/cli/remote_control/utils.py:build_connect_url
    # repo_created_date: 2025-11-30 | real docstring, hard
    {
        "complexity": "hard",
        "code": '''\
def build_connect_url(base_url: str, bridge_id: str) -> str:
    """Return human-facing connect URL for a bridge id."""
    template = os.getenv(CONNECT_TEMPLATE_ENV, "").strip()
    if template:
        try:
            return template.format(base_url=base_url.rstrip("/"), bridge_id=bridge_id)
        except Exception:
            pass

    parsed = urlparse(base_url.strip())
    scheme = parsed.scheme or "https"
    hostname = (parsed.hostname or "").strip()
    if not hostname:
        return f"{base_url.rstrip('/')}/code?bridge={bridge_id}"

    app_host = hostname
    for prefix in ("api.", "api-", "gateway."):
        if app_host.startswith(prefix):
            app_host = app_host[len(prefix) :]
            break

    default_port = 443 if scheme == "https" else 80
    if parsed.port and parsed.port != default_port:
        app_host = f"{app_host}:{parsed.port}"

    return f"{scheme}://{app_host}/code?bridge={bridge_id}"
''',
        "reference": 'Return human-facing connect URL for a bridge id.',
    },

    # code_summarization | posit-dev/querychat:pkg-py/src/querychat/_querychat_core.py:create_app_state
    # repo_created_date: 2025-03-13 | real docstring, hard
    {
        "complexity": "hard",
        "code": '''\
def create_app_state(
    data_source: DataSource,
    client_factory: ClientFactory,
    greeting: Optional[str] = None,
) -> AppState:
    """Create AppState with callbacks connected via holder pattern."""
    state_holder: dict[str, AppState | None] = {"state": None}

    def update_callback(data: UpdateDashboardData) -> None:
        state = state_holder["state"]
        if state is None:
            raise RuntimeError("Callback invoked before state initialization")
        state.update_dashboard(data)

    def reset_callback() -> None:
        state = state_holder["state"]
        if state is None:
            raise RuntimeError("Callback invoked before state initialization")
        state.reset_dashboard()

    client = client_factory(update_callback, reset_callback)
    state = AppState(
        data_source=data_source,
        client=client,
        greeting=greeting,
    )
    state_holder["state"] = state
    return state
''',
        "reference": 'Create AppState with callbacks connected via holder pattern.',
    },

    # code_summarization | quantmew/ripperdoc:ripperdoc/cli/remote_control/utils.py:decode_work_secret
    # repo_created_date: 2025-11-30 | real docstring, hard
    {
        "complexity": "hard",
        "code": '''\
def decode_work_secret(encoded_secret: str) -> WorkSecret:
    """Decode and validate a base64url work secret payload."""
    if not encoded_secret:
        raise ValueError("empty work secret")
    raw = base64url_decode(encoded_secret).decode("utf-8")
    payload = json.loads(raw)
    if not isinstance(payload, dict):
        raise ValueError("work secret payload must be a JSON object")

    version = payload.get("version")
    if version != 1:
        raise ValueError(f"unsupported work secret version: {version!r}")

    session_ingress_token = payload.get("session_ingress_token")
    if not isinstance(session_ingress_token, str) or not session_ingress_token.strip():
        raise ValueError("missing or empty session_ingress_token")

    api_base_url = payload.get("api_base_url")
    if api_base_url is not None and not isinstance(api_base_url, str):
        raise ValueError("api_base_url must be a string when provided")

    return WorkSecret(
        version=1,
        session_ingress_token=session_ingress_token.strip(),
        api_base_url=api_base_url.strip() if isinstance(api_base_url, str) and api_base_url.strip() else None,
    )
''',
        "reference": 'Decode and validate a base64url work secret payload.',
    },

    # code_summarization | jinwandalaohu66/PythonIDE-iOS:script_library/scripts/basic/script_mndbzbxy.py:evaluate_expression
    # repo_created_date: 2026-02-24 | real docstring, hard
    {
        "complexity": "hard",
        "code": '''\
def evaluate_expression(self, expr_str, x_vals):
        """计算表达式值，返回y数组，若全部无效则返回None"""
        try:
            processed = preprocess_expr(expr_str)
            namespace = {
                'math': math,
                'np': np,
                'sqrt': math.sqrt,
                'sin': math.sin,
                'cos': math.cos,
                'tan': math.tan,
                'pi': math.pi,
                'e': math.e
            }
            code = compile(f'lambda x: {processed}', '<string>', 'eval')
            f = eval(code, namespace)
            y_vals = []
            for x in x_vals:
                try:
                    y = f(x)
                    if isinstance(y, complex) or not np.isfinite(y):
                        y = np.nan
                    y_vals.append(y)
                except:
                    y_vals.append(np.nan)
            y_arr = np.array(y_vals)
            if np.all(np.isnan(y_arr)):
                messagebox.showerror("无效表达式", "表达式在所有x上均无有效值，请检查输入。")
                return None
            return y_arr
        except Exception as e:
            messagebox.showerror("表达式错误", f"解析表达式出错：\n{str(e)}")
            return None
''',
        "reference": '计算表达式值，返回y数组，若全部无效则返回None',
    },

    # code_summarization | PlatformNetwork/platform:src/platform_network/db/repositories.py:get_by_slug
    # repo_created_date: 2025-04-26 | real docstring, hard
    {
        "complexity": "hard",
        "code": '''\
async def get_by_slug(self, slug: str) -> Challenge | None:
        """Return a challenge by slug with all registry relationships loaded."""

        result = await self._session.execute(
            select(Challenge)
            .where(Challenge.slug == slug)
            .options(
                selectinload(Challenge.image),
                selectinload(Challenge.auth),
                selectinload(Challenge.resources),
                selectinload(Challenge.volumes),
                selectinload(Challenge.secrets),
                selectinload(Challenge.env),
                selectinload(Challenge.capabilities),
                selectinload(Challenge.routes),
            )
        )
        return result.scalar_one_or_none()
''',
        "reference": 'Return a challenge by slug with all registry relationships loaded.',
    },

    # code_summarization | dddabtc/winremote-mcp:src/winremote/desktop.py:take_screenshot
    # repo_created_date: 2026-02-08 | real docstring, hard
    {
        "complexity": "hard",
        "code": '''\
def take_screenshot(quality: int = 75, max_width: int = 0, monitor: int = 0) -> str:
    """Capture screen, return base64 JPEG. Resizes if wider than max_width.

    Args:
        quality: JPEG quality 1-100.
        max_width: Max width in pixels. 0=no resize (native resolution).
        monitor: 0=all monitors, 1/2/3=specific monitor.
    """
    if monitor == 0:
        img = ImageGrab.grab(all_screens=True)
    else:
        bbox = _get_monitor_bbox(monitor)
        img = ImageGrab.grab(bbox=bbox)
    # Resize if needed
    if max_width > 0 and img.width > max_width:
        ratio = max_width / img.width
        new_height = int(img.height * ratio)
        img = img.resize((max_width, new_height), resample=3)  # LANCZOS
    # Convert to JPEG
    if img.mode in ("RGBA", "LA"):
        img = img.convert("RGB")
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=quality, optimize=True)
    return base64.b64encode(buf.getvalue()).decode()
''',
        "reference": 'Capture screen, return base64 JPEG. Resizes if wider than max_width.',
    },

    # code_summarization | PlatformNetwork/platform:src/platform_network/db/repositories.py:get
    # repo_created_date: 2025-04-26 | real docstring, hard
    {
        "complexity": "hard",
        "code": '''\
async def get(self, challenge_id: uuid.UUID) -> Challenge | None:
        """Return a challenge by ID with all registry relationships loaded."""

        result = await self._session.execute(
            select(Challenge)
            .where(Challenge.id == challenge_id)
            .options(
                selectinload(Challenge.image),
                selectinload(Challenge.auth),
                selectinload(Challenge.resources),
                selectinload(Challenge.volumes),
                selectinload(Challenge.secrets),
                selectinload(Challenge.env),
                selectinload(Challenge.capabilities),
                selectinload(Challenge.routes),
            )
        )
        return result.scalar_one_or_none()
''',
        "reference": 'Return a challenge by ID with all registry relationships loaded.',
    },

    # code_summarization | jinwandalaohu66/PythonIDE-iOS:script_library/scripts/basic/script_mndbzbxy.py:init_plot
    # repo_created_date: 2026-02-24 | real docstring, hard
    {
        "complexity": "hard",
        "code": '''\
def init_plot(self):
        """初始化 matplotlib 图形，设置坐标轴样式和固定刻度间隔为1"""
        self.fig = Figure(figsize=(6, 4), dpi=100, facecolor='white')
        self.ax = self.fig.add_subplot(111)
        self.canvas = FigureCanvasTkAgg(self.fig, master=self.master)
        self.canvas.get_tk_widget().pack(fill=tk.BOTH, expand=True, padx=15, pady=10)

        self.ax.grid(True, linestyle='--', alpha=0.7)
        self.ax.axhline(0, color='k', linewidth=0.8)
        self.ax.axvline(0, color='k', linewidth=0.8)
        self.ax.set_xlabel('x', fontsize=10)
        self.ax.set_ylabel('y', fontsize=10)
        self.ax.set_title('函数图像', fontsize=12)

        # x轴固定刻度间隔1，范围-10~10
        self.ax.set_xlim(-10, 10)
        self.ax.xaxis.set_major_locator(MultipleLocator(1))
        self.ax.xaxis.set_minor_locator(MultipleLocator(0.5))

        # y轴暂用自动，绘图时会根据数据重新调整
        self.ax.yaxis.set_major_locator(AutoLocator())
        self.fig.tight_layout()
        self.canvas.draw()
''',
        "reference": '初始化 matplotlib 图形，设置坐标轴样式和固定刻度间隔为1',
    },

    # code_summarization | tiptop-robot/tiptop:tiptop/perception/m2t2.py:generate_grasps_async
    # repo_created_date: 2026-02-18 | real docstring, hard
    {
        "complexity": "hard",
        "code": '''\
async def generate_grasps_async(
    session: aiohttp.ClientSession,
    server_url: str,
    scene_xyz: Float[np.ndarray, "n 3"],
    scene_rgb: Float[np.ndarray, "n 3"],
    grasp_threshold: float = 0.035,
    num_grasps: int = 200,
    num_points: int = 16384,
    num_runs: int = 5,
    apply_bounds: bool = True,
):
    """
    Generate grasps from point cloud using M2T2 server (async version).
    Note: the coordinate frame of the grasps are in M2T2's convention.
    """
    start_time = time.perf_counter()
    payload = _build_payload(scene_xyz, scene_rgb, grasp_threshold, num_points, num_runs, apply_bounds)
    endpoint = os.path.join(server_url.rstrip("/"), "predict")

    _log.debug(f"Sending inference request to M2T2 server at {endpoint}")
    async with session.post(endpoint, json=payload, timeout=aiohttp.ClientTimeout(total=30.0)) as response:
        result = await response.json()

    outputs = _process_m2t2_response(result, num_grasps)
    duration = time.perf_counter() - start_time
    _log.info(f"M2T2 inference time={duration:.2f}s")
    return outputs
''',
        "reference": "Generate grasps from point cloud using M2T2 server (async version). Note: the coordinate frame of the grasps are in M2T2's convention.",
    },

    # code_summarization | tteon/seocho:examples/teaching/_shared/compat.py:format_ontology_block
    # repo_created_date: 2025-08-08 | real docstring, hard
    {
        "complexity": "hard",
        "code": '''\
def format_ontology_block(
    ontology: Any,
    sl: "OntologySlice",
    *,
    max_classes: int = 10,
    max_relationships: int = 12,
) -> str:
    """Render the slice as the "Block 1" prompt fragment used in ch01/ch03.

    Output shape::

        CLASSES (use ONLY these labels):
          - Company: A legal entity...
          - Risk: ...
        RELATIONSHIPS:
          - HAS_RISK: (Company) -> (Risk)
    """
    summary = slice_summary(ontology, sl)
    cls_lines = [
        f"  - {c['name']}: {(c['description'] or '').strip()[:80]}"
        for c in summary["classes"][:max_classes]
    ]
    rel_lines = [
        f"  - {r['name']}: ({r['source']}) -> ({r['target']})"
        for r in summary["relationships"][:max_relationships]
    ]
    body = "CLASSES (use ONLY these labels):\n" + "\n".join(cls_lines)
    if rel_lines:
        body += "\n\nRELATIONSHIPS:\n" + "\n".join(rel_lines)
    return body
''',
        "reference": 'Render the slice as the "Block 1" prompt fragment used in ch01/ch03.',
    },

    # code_summarization | tiptop-robot/tiptop:tiptop/perception/cameras/__init__.py:get_depth_estimator
    # repo_created_date: 2026-02-18 | real docstring, hard
    {
        "complexity": "hard",
        "code": '''\
def get_depth_estimator(cam: Camera) -> DepthEstimator:
    """Get the appropriate FoundationStereo depth estimator for the given camera. Call once per camera."""
    if isinstance(cam, ZedCamera):
        intrinsics = cam.get_intrinsics()

        async def _zed_estimate(session: aiohttp.ClientSession, f: Frame) -> np.ndarray:
            return await zed_infer_depth_async(session, f, intrinsics)  # type: ignore[arg-type]

        return _zed_estimate
    elif isinstance(cam, RealsenseCamera):
        intrinsics = cam.get_intrinsics()

        async def _rs_estimate(session: aiohttp.ClientSession, f: Frame) -> np.ndarray:
            return await rs_infer_depth_async(session, f, intrinsics)  # type: ignore[arg-type]

        return _rs_estimate
    else:
        raise ValueError(f"No depth estimator available for camera type: {type(cam).__name__}")
''',
        "reference": 'Get the appropriate FoundationStereo depth estimator for the given camera. Call once per camera.',
    },

    # code_summarization | tiptop-robot/tiptop:tiptop/perception/cameras/zed_camera.py:zed_infer_depth_async
    # repo_created_date: 2026-02-18 | real docstring, hard
    {
        "complexity": "hard",
        "code": '''\
async def zed_infer_depth_async(
    session: aiohttp.ClientSession,
    frame: ZedFrame,
    intrinsics: ZedIntrinsics,
) -> Float[np.ndarray, "h w"]:
    """Estimate depth from Zed frame and intrinsics using FoundationStereo. Async version."""
    from tiptop.perception.foundation_stereo import infer_depth_async

    cfg = tiptop_cfg()
    K_left = intrinsics.K_left
    depth = await infer_depth_async(
        session,
        cfg.perception.foundation_stereo.url,
        left_rgb=cv2.cvtColor(frame.left_bgra, cv2.COLOR_BGRA2RGB),
        right_rgb=cv2.cvtColor(frame.right_bgra, cv2.COLOR_BGRA2RGB),
        fx=K_left[0, 0],
        fy=K_left[1, 1],
        cx=K_left[0, 2],
        cy=K_left[1, 2],
        baseline=intrinsics.baseline,
    )
    return depth
''',
        "reference": 'Estimate depth from Zed frame and intrinsics using FoundationStereo. Async version.',
    },

    # code_summarization | dddabtc/winremote-mcp:src/winremote/desktop.py:enumerate_windows
    # repo_created_date: 2026-02-08 | real docstring, hard
    {
        "complexity": "hard",
        "code": '''\
def enumerate_windows() -> list[WindowInfo]:
    """List all visible top-level windows."""
    if not HAS_WIN32:
        raise RuntimeError("pywin32 not installed — run `pip install pywin32`")
    results: list[WindowInfo] = []

    def _cb(hwnd: int, _extra: None) -> bool:
        if not win32gui.IsWindowVisible(hwnd):
            return True
        title = win32gui.GetWindowText(hwnd)
        if not title:
            return True
        rect = win32gui.GetWindowRect(hwnd)
        try:
            _, pid = win32process.GetWindowThreadProcessId(hwnd)
        except Exception:
            pid = 0
        results.append(WindowInfo(handle=hwnd, title=title, rect=rect, visible=True, pid=pid))
        return True

    win32gui.EnumWindows(_cb, None)
    return results
''',
        "reference": 'List all visible top-level windows.',
    },

    # code_summarization | quantmew/ripperdoc:ripperdoc/cli/remote_control/api.py:create_code_session
    # repo_created_date: 2025-11-30 | real docstring, hard
    {
        "complexity": "hard",
        "code": '''\
def create_code_session(
        self,
        base_url: str,
        access_token: str,
        title: str,
        timeout_sec: float = 10.0,
        tags: Optional[List[str]] = None,
    ) -> Optional[str]:
        """Create a session via the v2 /v1/code/sessions endpoint (no env_id)."""
        payload: Dict[str, Any] = {"title": title, "events": [], "source": "remote-control"}
        if tags:
            payload["tags"] = tags
        status, data = self._request_json(
            "POST",
            f"{base_url}/v1/code/sessions",
            payload=payload,
            timeout_sec=timeout_sec,
            bearer_token=access_token.strip(),
        )
        if status not in {200, 201}:
            return None
        if not isinstance(data, dict):
            return None
        session_id = data.get("id")
        if isinstance(session_id, str) and session_id.strip():
            return session_id.strip()
        return None
''',
        "reference": 'Create a session via the v2 /v1/code/sessions endpoint (no env_id).',
    },

    # code_summarization | dddabtc/winremote-mcp:src/winremote/process_mgr.py:get_system_info
    # repo_created_date: 2026-02-08 | real docstring, hard
    {
        "complexity": "hard",
        "code": '''\
def get_system_info() -> str:
    """Return system info: CPU, memory, disk, network, uptime."""
    import datetime
    import platform

    cpu_pct = psutil.cpu_percent(interval=0.5)
    cpu_count = psutil.cpu_count()
    mem = psutil.virtual_memory()
    disk = psutil.disk_usage("C:\\") if platform.system() == "Windows" else psutil.disk_usage("/")
    boot = datetime.datetime.fromtimestamp(psutil.boot_time())
    uptime = datetime.datetime.now() - boot

    net = psutil.net_io_counters()

    lines = [
        f"**System:** {platform.system()} {platform.release()} ({platform.machine()})",
        f"**CPU:** {cpu_pct}% ({cpu_count} cores)",
        f"**Memory:** {mem.percent}% — {mem.used // 1048576}MB / {mem.total // 1048576}MB",
        f"**Disk (C:):** {disk.percent}% — {disk.used // (1024**3)}GB / {disk.total // (1024**3)}GB",
        f"**Network:** Sent {net.bytes_sent // 1048576}MB / Recv {net.bytes_recv // 1048576}MB",
        f"**Uptime:** {str(uptime).split('.')[0]} (boot: {boot.strftime('%Y-%m-%d %H:%M')})",
    ]
    return "\n".join(lines)
''',
        "reference": 'Return system info: CPU, memory, disk, network, uptime.',
    },

    # code_summarization | dddabtc/winremote-mcp:src/winremote/desktop.py:show_notification
    # repo_created_date: 2026-02-08 | real docstring, hard
    {
        "complexity": "hard",
        "code": '''\
def show_notification(title: str, message: str) -> str:
    """Show a Windows toast notification via PowerShell."""
    import subprocess
    from xml.sax.saxutils import escape as xml_escape

    safe_title = xml_escape(title)
    safe_message = xml_escape(message)

    ps = f"""
[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime] | Out-Null
[Windows.Data.Xml.Dom.XmlDocument, Windows.Data.Xml.Dom.XmlDocument, ContentType = WindowsRuntime] | Out-Null
$template = @"
<toast>
  <visual><binding template="ToastGeneric">
    <text>{safe_title}</text>
    <text>{safe_message}</text>
  </binding></visual>
</toast>
"@
$xml = New-Object Windows.Data.Xml.Dom.XmlDocument
$xml.LoadXml($template)
$toast = [Windows.UI.Notifications.ToastNotification]::new($xml)
[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier("winremote-mcp").Show($toast)
"""
    try:
        subprocess.run(["powershell", "-NoProfile", "-Command", ps], timeout=10, capture_output=True)
        return "Notification shown"
    except Exception as e:
        return f"Failed: {e}"
''',
        "reference": 'Show a Windows toast notification via PowerShell.',
    },

    # code_summarization | posit-dev/querychat:pkg-py/src/querychat/_dash_ui.py:chat_container_ui
    # repo_created_date: 2025-03-13 | real docstring, hard
    {
        "complexity": "hard",
        "code": '''\
def chat_container_ui(ids: IDs) -> list[Component]:
    """Create the chat UI container (messages + input)."""
    import dash_bootstrap_components as dbc

    from dash import html

    return [
        html.Div(
            id=ids.chat_history,
            className="querychat-chat-history",
        ),
        dbc.InputGroup(
            [
                dbc.Input(
                    id=ids.chat_input,
                    placeholder="Ask a question about your data...",
                    type="text",
                ),
                dbc.Button(
                    "Send",
                    id=ids.send_button,
                    color="primary",
                ),
            ]
        ),
        html.Div(
            dbc.Spinner(
                size="sm",
                color="primary",
                spinner_class_name="ms-2",
            ),
            id=ids.loading_indicator,
            className="querychat-loading d-none",
        ),
    ]
''',
        "reference": 'Create the chat UI container (messages + input).',
    },

    # code_summarization | posit-dev/querychat:pkg-py/src/querychat/_querychat_core.py:get_display_messages
    # repo_created_date: 2025-03-13 | real docstring, hard
    {
        "complexity": "hard",
        "code": '''\
def get_display_messages(self) -> list[DisplayMessage]:
        """
        Extract displayable messages from chatlas turns.

        Returns list of DisplayMessage dicts for UI rendering.
        Tool results are included in assistant messages.
        Doesn't include the greeting prompt.
        """
        messages: list[DisplayMessage] = []

        # tool_result_role="assistant" puts tool results in assistant turns
        for turn in self.client.get_turns(tool_result_role="assistant"):
            text_parts = [format_chunk(content) for content in turn.contents]

            if text_parts:
                text = "\n\n".join(text_parts)
                # Skip the greeting prompt - it's an internal message
                if turn.role == "user" and text == GREETING_PROMPT:
                    continue
                messages.append({"role": turn.role, "content": text})

        return messages
''',
        "reference": 'Extract displayable messages from chatlas turns.',
    },

    # code_summarization | posit-dev/querychat:pkg-py/src/querychat/_dash_ui.py:chat_messages_ui
    # repo_created_date: 2025-03-13 | real docstring, hard
    {
        "complexity": "hard",
        "code": '''\
def chat_messages_ui(state: AppState) -> list[Component]:
    """Render chat messages as Dash components."""
    from dash import dcc, html

    chat_elements = []
    for msg in state.get_display_messages():
        role_class = (
            "querychat-message-user"
            if msg["role"] == "user"
            else "querychat-message-assistant"
        )
        class_name = f"querychat-message {role_class}"

        if msg["role"] == "assistant":
            content = prepare_content_for_markdown(msg["content"])
        else:
            content = msg["content"]

        chat_elements.append(
            html.Div(
                [
                    html.Strong(msg["role"].title() + ": "),
                    dcc.Markdown(content, dangerously_allow_html=True),  # pyright: ignore[reportPrivateImportUsage]
                ],
                className=class_name,
            )
        )
    return chat_elements
''',
        "reference": 'Render chat messages as Dash components.',
    },
]


class CodeSummarization(Task):
    family = "generation"
    complexity = "mixed"
    threshold = 0.4

    def examples(self) -> list[dict[str, Any]]:
        return EXAMPLES

    def prompt(self, example: dict[str, Any]) -> str:
        return (
            "Summarize the following Python function in exactly one sentence.\n"
            "Respond with ONLY the summary sentence, nothing else.\n\n"
            f"```python\n{example['code']}```\n"
            "Summary:"
        )

    def eval(self, example: dict[str, Any], output: str) -> float:
        # Take the first non-empty line as the summary.
        first = next((ln.strip() for ln in output.splitlines() if ln.strip()), "")
        return rouge_l(first, example["reference"])
