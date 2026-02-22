## The Ticket

**The Ticket** is a small Python "vibe coding" agent that pulls yesterday's scores from the BALLDONTLIE sports API and highlights the best games on the slate.

### What it does

- **Leagues covered**:
  - NBA
  - NHL
  - MLB
  - English Premier League (EPL)
  - UEFA Champions League (UCL)
- **Close game logic**:
  - **NBA**: games decided by **5 points or fewer**
  - **NHL / Soccer (EPL & UCL)**: games decided by **1 goal or fewer**
  - **MLB**: games decided by **1 run or fewer**
- **Output**:
  - A single `formatted_summary()` function that returns a clean, human‑readable multi‑line string.
  - When run as a script, it prints yesterday's "ticket" to stdout.

### Setup

1. **Install dependencies**

   ```bash
   pip install -r requirements.txt
   ```

2. **Get a BALLDONTLIE API key**

   - Sign up at `https://balldontlie.io/`
   - Copy your API key

3. **Export your key**

   ```bash
   export BALLDONTLIE_API_KEY="your-key-here"
   ```

### Running The Ticket

```bash
python main.py
```

You should see a summary like:

```text
The Ticket — Yesterday's Slate (2026-02-21)
------------------------------------------------

NBA
---
  BOS 110 – LAL 108 (Final) [Must-Watch Highlight]
  NYK 104 – BKN 96 (Final)

...
```

You can also import `formatted_summary` from `main.py` and use it inside another app:

```python
from main import formatted_summary

print(formatted_summary())
```

