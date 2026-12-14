import unittest
from types import SimpleNamespace

from cogs.bounty_cog import _bounty_embed_description
from utils.utils import CREDITS_EMOJI


class RewardEmojiRenderingTests(unittest.TestCase):
    def test_bounty_render_uses_shared_credits_emoji(self):
        bounty = SimpleNamespace(
            target="The courier",
            stars=2,
            client="A concerned employer",
            reward=750,
            description="Recover the stolen cargo.",
        )

        rendered = _bounty_embed_description(bounty)

        self.assertIn(f"Reward: {CREDITS_EMOJI} **750**", rendered)


if __name__ == "__main__":
    unittest.main()
