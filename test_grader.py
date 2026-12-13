"""Run with:  python test_grader.py   (no installs needed)"""
import grader

PASSAGE = open("sample_passage.txt").read()

GOOD = ("Pollinators like bees and butterflies matter because a large share of our food crops, such as apples, "
        "almonds and coffee, rely on them. Their numbers have dropped mainly due to habitat loss, pesticides and "
        "climate change, which can make flowers bloom before pollinators appear. For example, farmers who plant "
        "wildflower strips and spray less have seen better yields, so protecting pollinators is also an economic "
        "issue, not just an environmental one. Therefore, if nothing is done, food could get more expensive and less varied.")
WEAK = "Bees are important and they are dying. We should save them."
OFFTOPIC = ("Football is a popular sport played in many countries. Many people enjoy watching matches on weekends, and "
            "the players train hard every day to improve their skills and fitness for the big tournament that happens each year. "
            "Because of this the sport remains very popular and fans travel far to support their favourite teams.")
COPIED = " ".join(PASSAGE.split(". ")[:5]) + "."

if __name__ == "__main__":
    qs = grader.generate_questions(PASSAGE)
    assert len(qs) == 3, "expected 3 questions"
    rubric = qs[0]["rubric"]
    print("Q:", qs[0]["question"], "\n")
    scores = {}
    for name, ans in [("good", GOOD), ("weak", WEAK), ("off-topic", OFFTOPIC), ("copied", COPIED)]:
        r = grader.grade(ans, PASSAGE, rubric)
        scores[name] = r["total"]
        print(f"{name:10s} -> {r['total']:3d}/100 ({r['band']})  review={r['needs_teacher_review']}  {r['criteria']}")
    assert scores["good"] > scores["weak"] > scores["off-topic"], scores
    assert scores["off-topic"] <= 25, "off-topic filler must be capped"
    assert scores["copied"] < scores["good"] + 15
    print("\nAll checks passed.")
