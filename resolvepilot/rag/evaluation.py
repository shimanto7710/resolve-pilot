"""Run from the project root with python -m resolvepilot.rag.evaluation."""

import json
from pathlib import Path

from .pipeline import PolicyRAG
from .relevance_filter import RelevanceFilter


class RetrievalEvaluator:
    def __init__(self, rag: PolicyRAG):
        self.rag = rag

    def evaluate(self, path: Path, top_k: int = 3) -> list[dict]:
        """Run the graph once per question and keep all three stages."""
        if top_k < 1:
            raise ValueError("top_k must be positive")

        cases = json.loads(path.read_text(encoding="utf-8"))
        rows = []
        for case in cases:
            query = case["query"].strip()
            state = self.rag.graph.invoke({"query": query, "top_k": top_k})
            rows.append(
                {
                    "query": query,
                    "expected": case["relevant_sections"],
                    "hybrid": [
                        d.metadata["chunk_id"] for d in state["candidates"][:top_k]
                    ],
                    "reranked": [d.metadata["chunk_id"] for d, _ in state["ranked"]],
                    "scores": [float(score) for _, score in state["ranked"]],
                    "filtered": [d.metadata["chunk_id"] for d, _ in state["results"]],
                }
            )
        return rows

    @staticmethod
    def compare_thresholds(rows: list[dict]) -> None:
        """Reuse the same scores. Wrong matches on negative queries count against precision."""
        relevant = sum(len(set(row["expected"])) for row in rows)
        negatives = sum(not row["expected"] for row in rows)
        print("Threshold   Margin   Precision   Recall      F1   Rejected")
        for threshold in (-8, -6, -4, -2, 0, 1, 2, 3, 4):
            for margin in (None, 1, 2, 3):
                correct = returned = rejected = 0
                for row in rows:
                    scores = row["scores"]
                    cutoff = RelevanceFilter.cutoff(scores, threshold, margin)
                    kept = {key for key, score in zip(row["reranked"], scores, strict=True)
                            if score >= cutoff}
                    returned += len(kept)
                    correct += len(kept.intersection(row["expected"]))
                    if not row["expected"] and not kept:
                        rejected += 1

                precision = correct / returned if returned else 0
                recall = correct / relevant if relevant else 0
                f1 = 2 * correct / (returned + relevant) if returned + relevant else 0
                rejection = f"{rejected}/{negatives}" if negatives else "n/a"
                print(f"{threshold:9} {str(margin):>8} {precision:11.1%}"
                      f" {recall:8.1%} {f1:7.1%} {rejection:>10}")

    @staticmethod
    def print_report(rows: list[dict]) -> None:
        """Top-1 and hit rate are per question. Precision and recall pool sections."""
        positive = [row for row in rows if row["expected"]]
        negative = [row for row in rows if not row["expected"]]

        if positive:
            print(f"Questions with a matching policy: {len(positive)}")
            print("Stage         Top-1      Hit   Precision   Recall")
            for stage in ("hybrid", "reranked", "filtered"):
                first = hits = correct = returned = relevant = 0
                for row in positive:
                    expected = set(row["expected"])
                    found = row[stage]
                    matches = expected.intersection(found)
                    if found and found[0] in expected:
                        first += 1
                    if matches:
                        hits += 1
                    correct += len(matches)
                    returned += len(found)
                    relevant += len(expected)

                precision = correct / returned if returned else 0
                print(
                    f"{stage:<10} {first/len(positive):8.1%} {hits/len(positive):8.1%}"
                    f" {precision:11.1%} {correct/relevant:8.1%}"
                )

        rejected = sum(not row["filtered"] for row in negative)
        if negative:
            print(f"Correctly returned no policy: {rejected}/{len(negative)}")
        else:
            print("No out-of-scope questions in this dataset.")

        print("\nMissing expected sections or unexpected answers:")
        for row in rows:
            expected = set(row["expected"])
            if expected.difference(row["filtered"]) or (
                not expected and row["filtered"]
            ):
                print(row["query"])
                print("  Expected:", row["expected"], "Returned:", row["filtered"])


if __name__ == "__main__":
    from resolvepilot.db.connection import database_from_env
    from resolvepilot.db.policies import PostgresPolicyRepository
    from .data_process import DocumentProcessor
    from .rag_settings import RAGSettings

    data = Path(__file__).resolve().parents[2] / "data"
    settings = RAGSettings(policy_directory=data / "policies", data_source="postgres")
    repository = PostgresPolicyRepository(database_from_env(prompt=False))
    rag = PolicyRAG(DocumentProcessor(settings, repository))
    evaluator = RetrievalEvaluator(rag)
    print(f"Top 3 results, threshold {settings.relevance_threshold}, margin {settings.relevance_margin}")
    rows = evaluator.evaluate(data / "evaluation/policy_queries.json")
    rows.extend(evaluator.evaluate(data / "evaluation/negative_policy_queries.json"))
    evaluator.print_report(rows)
    evaluator.compare_thresholds(rows)
