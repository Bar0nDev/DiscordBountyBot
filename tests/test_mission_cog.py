import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from cogs.mission_cog import MissionCog


class FakeMissionQuery:
    def filter_by(self, **filters):
        return self

    def all(self):
        return []


class FakeMissionSession:
    def __init__(self):
        self.added = []
        self.query_object = FakeMissionQuery()
        self.committed = False
        self.closed = False

    def query(self, model):
        return self.query_object

    def add(self, mission):
        self.added.append(mission)

    def commit(self):
        self.committed = True

    def close(self):
        self.closed = True


class MissionCreationTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.ctx = SimpleNamespace(
            author=SimpleNamespace(id=1),
            send=AsyncMock(),
        )
        self.cog = MissionCog(SimpleNamespace())

    async def test_add_mission_accepts_raw_hybrid_command_values(self):
        session = FakeMissionSession()

        with patch("cogs.mission_cog.Session", return_value=session), patch(
            "cogs.mission_cog.confirm_action", new=AsyncMock(return_value=True)
        ):
            await MissionCog.add_mission.callback(
                self.cog,
                self.ctx,
                "destroy rebel base",
                "A detailed extraction job.",
                250,
                "Hard",
                "Mandalorian",
            )

        mission = session.added[0]
        self.assertEqual(mission.title, "Destroy Rebel Base")
        self.assertEqual(mission.difficulty, "Hard")
        self.assertEqual(mission.faction, "Mandalorian")
        self.assertEqual(mission.reward, 250)
        self.assertTrue(session.committed)
        self.assertTrue(session.closed)

    async def test_add_mission_accepts_choice_objects(self):
        session = FakeMissionSession()

        with patch("cogs.mission_cog.Session", return_value=session), patch(
            "cogs.mission_cog.confirm_action", new=AsyncMock(return_value=True)
        ):
            await MissionCog.add_mission.callback(
                self.cog,
                self.ctx,
                "Secure the depot",
                "Recover the stolen supplies.",
                "400",
                SimpleNamespace(value="Extreme"),
                SimpleNamespace(value="Rogue"),
            )

        mission = session.added[0]
        self.assertEqual(mission.difficulty, "Extreme")
        self.assertEqual(mission.faction, "Rogue")
        self.assertEqual(mission.reward, 400)

    async def test_invalid_mission_is_rejected_before_confirmation(self):
        confirmation = AsyncMock(return_value=True)

        with patch("cogs.mission_cog.confirm_action", new=confirmation):
            await MissionCog.add_mission.callback(
                self.cog,
                self.ctx,
                " ",
                " ",
                -5,
                "Unknown",
                "Unknown",
            )

        confirmation.assert_not_awaited()
        message = self.ctx.send.await_args.args[0]
        self.assertIn("title cannot be blank", message)
        self.assertIn("reward must be a positive number", message)

    async def test_confirmation_embed_is_bounded(self):
        long_description = "A" * 10_000
        captured = {}

        async def confirm(ctx, embed):
            captured["embed"] = embed
            return False

        with patch("cogs.mission_cog.confirm_action", new=confirm):
            await MissionCog.add_mission.callback(
                self.cog,
                self.ctx,
                "Long Mission",
                long_description,
                100,
                "Easy",
                "Imperial",
            )

        self.assertLessEqual(len(captured["embed"].description), 3800)


if __name__ == "__main__":
    unittest.main()
