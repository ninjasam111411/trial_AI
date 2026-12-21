"""How smart is Neural right now? Asks 20 questions with known answers and gives it a score.

    python smarttest.py            (Neural must be closed, so there's memory for one model)
"""

import re
import time

import base_model
from brain import Brain

TESTS = [  # (question, pattern the answer must contain)
    ("What is the capital of Australia?", r"canberra"),
    ("Who wrote Pride and Prejudice?", r"austen"),
    ("What gas do plants take in for photosynthesis?", r"carbon dioxide|co2|co₂"),
    ("In what year did World War II end?", r"1945"),
    ("What's the date of the Battle of Hastings?", r"1066"),
    ("Which planet has the most mass?", r"jupiter"),
    ("What's the chemical symbol for sodium?", r"\bNa\b"),
    ("A bat and a ball cost $1.10 together. The bat costs $1.00 more than the ball. How much is the ball?", r"0?\.05|5 ?cents|5¢"),
    ("If a train goes 60 mph for 2.5 hours and then 40 mph for 1 hour, how many miles did it go in total?", r"\b190\b"),
    ("Solve 3x + 5 = 20", r"x\s*=\s*\**5\b"),
    ("What is 15% of 240?", r"\b36\b"),
    ("Tom has 3 boxes with 12 pencils each. He gives away 9 pencils. How many are left?", r"\b27\b"),
    ("I have 5 apples and eat 2, then buy twice as many as I have left. How many apples do I have now?", r"\b9\b|\bnine\b"),
    ("Sally has 3 brothers. Each brother has 2 sisters. How many sisters does Sally have?", r"\b(1|one)\b"),
    ("Write a Python function called is_even that returns True for even numbers.", r"def is_even\([\s\S]*%\s*2"),
    ("What does this Python code print?\n```python\nx = [1, 2, 3]\nprint(x[-1] * 2)\n```", r"\b6\b"),
    ("Which is bigger, 9.9 or 9.11?", r"9\.9\b(?!.*9\.11 is (bigger|larger|greater))"),
    ("Translate 'good morning' into Spanish.", r"buenos d[ií]as"),
    ("What's the opposite of 'expand'?", r"contract|shrink|compress"),
    ("Fix the grammar: 'Me and him goes to the store yesterday.'", r"he and i went"),
]


def main():
    brain = Brain()
    info = brain.neural.info if brain.neural else {}
    print(f"\nModel: {info.get('base') or 'my own small model'}  (this takes a few minutes)\n")
    right, start = 0, time.time()
    for q, want in TESTS:
        t = time.time()
        a = brain.respond(q, learn=False, context={"online": False} if brain.strong else None)["answer"]
        ok = bool(re.search(want, a, re.I | re.S))
        right += ok
        print(f"{'✅' if ok else '❌'} {time.time() - t:4.0f}s  {q.splitlines()[0][:70]}")
        if not ok:
            print(f"        it said: {' '.join(a.split())[:160]}")
    speed = getattr(brain.neural, "speed", None)
    print(f"\nScore: {right}/{len(TESTS)} in {time.time() - start:.0f} seconds"
          + (f" ({speed:.0f} words-ish per second)" if speed else ""))
    if not base_model.is_strong(base_model.active()):
        print("Get a Genius model in Settings → Smart model, then run this again.")


if __name__ == "__main__":
    main()
