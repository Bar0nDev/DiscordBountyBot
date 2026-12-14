import unittest
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from cogs.mission_cog import (
    MISSION_BOARD_LIMIT,
    MissionCog,
    _resolve_mission,
    _mission_embed_description,
)
from utils.utils import CREDITS_EMOJI


class FakeMissionQuery:
    def __init__(self, missions=None):
        self.missions = list(missions or [])

    def filter_by(self, **filters):
        for field, expected in filters.items():
            self.missions = [mission for mission in self.missions if getattr(mission, field) == expected]
        return self

    def order_by(self, *ordering):
        return self

    def all(self):
        return self.missions

    def count(self):
        return len(self.missions)


class FakeMissionSession:
    def __init__(self, missions=None):
        self.added = []
        self.missions = list(missions or [])
        self.query_object = FakeMissionQuery(self.missions)
        self.committed = False
        self.closed = False

    def query(self, model):
        return self.query_object

    def add(self, mission):
        self.added.append(mission)
        self.missions.append(mission)

    def add_all(self, missions):
        self.added.extend(missions)
        self.missions.extend(missions)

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

    def test_mission_render_uses_shared_credits_emoji(self):
        mission = SimpleNamespace(
            title="Recover the shipment",
            difficulty="Easy",
            availability="Available",
            reward=250,
            description="Retrieve the lost cargo.",
        )

        rendered = _mission_embed_description(mission)

        self.assertIn(f"Reward: {CREDITS_EMOJI} **250**", rendered)

    async def test_add_mission_allows_slot_30_but_rejects_slot_31(self):
        existing = [
            SimpleNamespace(
                title=f"Mission {index}",
                description="A mission.",
                reward=index,
                difficulty="Easy",
                faction="Rogue",
                availability="Available",
            )
            for index in range(1, MISSION_BOARD_LIMIT)
        ]
        session = FakeMissionSession(existing)

        with patch("cogs.mission_cog.Session", return_value=session), patch(
            "cogs.mission_cog.confirm_action", new=AsyncMock(return_value=True)
        ):
            await MissionCog.add_mission.callback(
                self.cog,
                self.ctx,
                "Mission 30",
                "A detailed extraction job.",
                250,
                "Easy",
                "Rogue",
            )

        self.assertEqual(len(session.added), 1)
        self.assertEqual(len(session.missions), MISSION_BOARD_LIMIT)

        full_session = FakeMissionSession(session.missions)
        self.ctx.send.reset_mock()
        with patch("cogs.mission_cog.Session", return_value=full_session), patch(
            "cogs.mission_cog.confirm_action", new=AsyncMock(return_value=True)
        ):
            await MissionCog.add_mission.callback(
                self.cog,
                self.ctx,
                "Mission 31",
                "A detailed extraction job.",
                250,
                "Easy",
                "Rogue",
            )

        self.assertFalse(full_session.added)
        self.assertIn("30", self.ctx.send.await_args.args[0])


class MissionBoundaryAndGenerationTests(unittest.IsolatedAsyncioTestCase):
    def _missions(self, count, faction="Rogue"):
        return [
            SimpleNamespace(
                id=index,
                title=f"Mission {index}",
                description="A mission.",
                reward=index,
                difficulty="Easy",
                faction=faction,
                availability="Available",
            )
            for index in range(1, count + 1)
        ]

    def test_numeric_board_id_30_resolves_and_31_is_rejected(self):
        session = FakeMissionSession(self._missions(MISSION_BOARD_LIMIT))

        mission, error = _resolve_mission(session, "30", "Rogue")
        self.assertIsNone(error)
        self.assertEqual(mission.id, 30)

        mission, error = _resolve_mission(session, "31", "Rogue")
        self.assertIsNone(mission)
        self.assertIn("1 and 30", error)

    async def test_pagination_never_exposes_more_than_25_select_options(self):
        session = FakeMissionSession(self._missions(MISSION_BOARD_LIMIT))
        ctx = SimpleNamespace(send=AsyncMock())
        ctx.send.return_value = SimpleNamespace()

        with patch("cogs.mission_cog.Session", return_value=session):
            await MissionCog.all_missions.callback(
                MissionCog(SimpleNamespace()),
                ctx,
                SimpleNamespace(value="Rogue"),
            )

        view = ctx.send.await_args.kwargs["view"]
        self.assertEqual(len(view.details_select.options), 25)
        self.assertEqual(len(view.pages), 2)
        view.current_page = 1
        view.update_buttons()
        self.assertEqual(
            [option.value for option in view.details_select.options],
            [str(index) for index in range(26, 31)],
        )
        view.stop()

    async def test_generation_clamps_prompt_and_save_to_remaining_slots(self):
        session = FakeMissionSession(self._missions(MISSION_BOARD_LIMIT - 1))
        generated = {
            "missions": [
                {
                    "title": "Generated mission",
                    "description": "A generated mission.",
                    "reward": 500,
                    "difficulty": "Hard",
                }
                for _ in range(3)
            ]
        }
        create = AsyncMock(
            return_value=SimpleNamespace(
                choices=[SimpleNamespace(message=SimpleNamespace(content=json.dumps(generated)))]
            )
        )
        client = SimpleNamespace(
            chat=SimpleNamespace(completions=SimpleNamespace(create=create))
        )
        interaction = SimpleNamespace(
            response=SimpleNamespace(defer=AsyncMock()),
            followup=SimpleNamespace(send=AsyncMock()),
        )

        with patch("cogs.mission_cog.Session", return_value=session), patch(
            "cogs.mission_cog.get_deepseek_client", return_value=client
        ):
            await MissionCog.generate_missions.callback(
                MissionCog(SimpleNamespace()),
                interaction,
                SimpleNamespace(value="Rogue"),
            )

        prompt = create.await_args.kwargs["messages"][0]["content"]
        self.assertIn("create 1 Star Wars-themed missions", prompt)
        self.assertEqual(len(session.added), 1)
        self.assertEqual(len(session.missions), MISSION_BOARD_LIMIT)


if __name__ == "__main__":
    unittest.main()
