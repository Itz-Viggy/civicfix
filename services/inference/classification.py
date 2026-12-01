"""Apply a reject option to the five OpenCLIP civic issue scores."""
import json
from pathlib import Path

POLICY_PATH = Path(__file__).with_name('classification_policy.json')


class CivicIssueClassifier:
    def __init__(self, runtime, prompts):
        self.runtime = runtime
        self.policy = json.loads(POLICY_PATH.read_text())
        runtime.set_prompts(prompts)
        alternatives = runtime.encode_prompts(self.policy['unclear'] + self.policy['unsupported'])
        self.prototypes = runtime.torch.cat((runtime.prototypes, alternatives))

    def classify(self, image):
        from experiments.first_model_exploration.benchmark import CATEGORIES, classify_scores

        scores, _, _ = self.runtime.score_image(image, self.prototypes)
        category_count = len(CATEGORIES)
        result = classify_scores(scores[:category_count])
        unclear_end = category_count + len(self.policy['unclear'])
        alternatives = {
            'unclear': max(scores[category_count:unclear_end]),
            'unsupported': max(scores[unclear_end:]),
        }
        alternative = max(alternatives, key=alternatives.__getitem__)
        best = result['scores'][result['predicted_category']]

        # These are model-specific cosine margins, independent of probability.
        if alternatives[alternative] >= best + self.policy['minimum_rejection_margin']:
            outcome = alternative
        elif best < self.policy['minimum_similarity']:
            outcome = 'unclear'
        else:
            outcome = 'supported'

        close_alternative = None
        if outcome == 'supported' and result['top1_margin'] < self.policy['minimum_category_margin']:
            ranked = sorted(CATEGORIES, key=result['scores'].__getitem__, reverse=True)
            close_alternative = ranked[1]
        return {**result, 'outcome': outcome, 'close_alternative': close_alternative,
                'predicted_category': result['predicted_category'] if outcome == 'supported' else None}
