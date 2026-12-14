import json
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from cogs.bounty_cog import (
    BOUNTY_BOARD_LIMIT,
    BountyCog,
    _resolve_bounty,
)


class FakeBountyQuery:
    def __init__(self, bounties):
        self.bounties = bounties

    def order_by(self, *ordering):
        return self

    def all(self):
        return list(self.bounties)


class FakeBountySession:
    def __init__(self, bounties=None):
        self.bounties = list(bounties or [])
        self.added = []
        self.committed = False
        self.closed = False

    def query(self, model):
        return FakeBountyQuery(self.bounties)

    def add(self, bounty):
        self.added.append(bounty)
        self.bounties.append(bounty)

    def commit(self):
        self.committed = True

    def rollback(self):
        pass

    def close(self):
        self.closed = True


def board_bounties(count):
    return [
        SimpleNamespace(
            id=index,
            target=f"Target {index}",
            description="A bounty.",
            reward=index,
            client="A client",
            stars=3,
        )
        for index in range(1, count + 1)
    ]


class BountyBoundaryTests(unittest.TestCase):
    def test_numeric_board_id_20_resolves_and_21_is_rejected(self):
        session = FakeBountySession(board_bounties(BOUNTY_BOARD_LIMIT))

        bounty, error = _resolve_bounty(session, "20")
        self.assertIsNone(error)
        self.assertEqual(bounty.id, 20)

        bounty, error = _resolve_bounty(session, "21")
        self.assertIsNone(bounty)
        self.assertIn("1 to 20", error)


class BountyCreationAndGenerationTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.ctx = SimpleNamespace(defer=AsyncMock(), send=AsyncMock())
        self.cog = BountyCog(SimpleNamespace())

    async def test_add_bounty_at_19_succeeds(self):
        session = FakeBountySession(board_bounties(BOUNTY_BOARD_LIMIT - 1))

        with patch("cogs.bounty_cog.Session", return_value=session), patch(
            "cogs.bounty_cog.confirm_action", new=AsyncMock(return_value=True)
        ):
            await BountyCog.add_bounty.callback(
                self.cog,
                self.ctx,
                "Wanted target",
                "A detailed bounty.",
                500,
                3,
                "A client",
            )

        self.assertEqual(len(session.added), 1)
        self.assertEqual(len(session.bounties), BOUNTY_BOARD_LIMIT)
        self.assertTrue(session.committed)

    async def test_add_bounty_at_20_is_blocked(self):
        session = FakeBountySession(board_bounties(BOUNTY_BOARD_LIMIT))

        with patch("cogs.bounty_cog.Session", return_value=session), patch(
            "cogs.bounty_cog.confirm_action", new=AsyncMock(return_value=True)
        ):
            await BountyCog.add_bounty.callback(
                self.cog,
                self.ctx,
                "Wanted target",
                "A detailed bounty.",
                500,
                3,
                "A client",
            )

        self.assertFalse(session.added)
        self.assertIn("20", self.ctx.send.await_args.args[0])

    async def test_generation_clamps_to_remaining_slots(self):
        session = FakeBountySession(board_bounties(BOUNTY_BOARD_LIMIT - 1))
        generated = {
            "bounties": [
                {
                    "target": "Generated target",
                    "description": "A generated bounty.",
                    "reward": 500,
                    "client": "A client",
                    "stars": 3,
                }
                for _ in range(3)
            ]
        }
        create = AsyncMock(
            return_value=SimpleNamespace(
                choices=[SimpleNamespace(message=SimpleNamespace(content=json.dumps(generated)))]
            )
        )
        client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))
        interaction = SimpleNamespace(
            response=SimpleNamespace(defer=AsyncMock()),
            followup=SimpleNamespace(send=AsyncMock()),
        )

        with patch("cogs.bounty_cog.Session", return_value=session), patch(
            "cogs.bounty_cog.get_deepseek_client", return_value=client
        ):
            await BountyCog.generate_bounties.callback(self.cog, interaction)

        prompt = create.await_args.kwargs["messages"][0]["content"]
        self.assertIn("generate 1 Star Wars-themed bounties", prompt)
        self.assertEqual(len(session.added), 1)
        self.assertEqual(len(session.bounties), BOUNTY_BOARD_LIMIT)

    async def test_generation_rechecks_after_network_await_before_saving(self):
        initial_session = FakeBountySession(board_bounties(BOUNTY_BOARD_LIMIT - 1))
        full_session = FakeBountySession(board_bounties(BOUNTY_BOARD_LIMIT))
        generated = {
            "bounties": [
                {
                    "target": "Generated target",
                    "description": "A generated bounty.",
                    "reward": 500,
                    "client": "A client",
                    "stars": 3,
                }
            ]
        }
        create = AsyncMock(
            return_value=SimpleNamespace(
                choices=[SimpleNamespace(message=SimpleNamespace(content=json.dumps(generated)))]
            )
        )
        client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))
        interaction = SimpleNamespace(
            response=SimpleNamespace(defer=AsyncMock()),
            followup=SimpleNamespace(send=AsyncMock()),
        )

        with patch("cogs.bounty_cog.Session", side_effect=[initial_session, full_session]), patch(
            "cogs.bounty_cog.get_deepseek_client", return_value=client
        ):
            await BountyCog.generate_bounties.callback(self.cog, interaction)

        self.assertFalse(initial_session.added)
        self.assertFalse(full_session.added)
        self.assertIn("board filled", interaction.followup.send.await_args.args[0])


if __name__ == "__main__":
    unittest.main()
