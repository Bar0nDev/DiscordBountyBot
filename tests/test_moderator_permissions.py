import unittest
from types import SimpleNamespace
from unittest.mock import patch

from utils import moderator_check, has_moderator_role


SERVER_ADMINISTRATOR_ID = 1389425405651587102
SERVER_MODERATOR_ID = 1389425413016518799
GAME_MASTER_ID = 1389425428598489089


def member(member_id=10, *, owner_id=None, roles=()):
    return SimpleNamespace(
        id=member_id,
        guild=SimpleNamespace(owner_id=owner_id),
        roles=tuple(roles),
    )


def role(role_id=None, name=""):
    return SimpleNamespace(id=role_id, name=name)


class ModeratorPermissionTests(unittest.TestCase):
    def setUp(self):
        patchers = (
            patch("utils.MODERATOR_ROLE_IDS", frozenset()),
            patch(
                "utils.MODERATOR_ROLE_NAMES",
                ("moderator", "mod", "mods", "moderators"),
            ),
            patch("utils.MODERATOR_ROLE_IDS_CONFIGURED", False),
            patch("utils.MODERATOR_ROLE_NAMES_CONFIGURED", False),
        )
        for patcher in patchers:
            patcher.start()
            self.addCleanup(patcher.stop)

    def test_owner_and_verified_role_ids_are_defaults(self):
        self.assertTrue(has_moderator_role(member(7, owner_id=7)))
        self.assertTrue(
            has_moderator_role(member(roles=(role(SERVER_ADMINISTRATOR_ID, "Renamed"),)))
        )
        self.assertTrue(
            has_moderator_role(member(roles=(role(SERVER_MODERATOR_ID, "Also renamed"),)))
        )
        self.assertTrue(
            has_moderator_role(member(roles=(role(GAME_MASTER_ID, "Renamed"),)))
        )

    def test_game_master_name_alone_and_trial_moderator_are_not_defaults(self):
        self.assertFalse(
            has_moderator_role(member(roles=(role(999, "Game Master"),)))
        )
        self.assertFalse(
            has_moderator_role(member(roles=(role(1000, "Trial Moderator"),)))
        )

    def test_default_names_are_preserved_but_lookalikes_are_not_trusted(self):
        self.assertTrue(has_moderator_role(member(roles=(role(name="Moderator"),))))
        self.assertTrue(has_moderator_role(member(roles=(role(name="MODS"),))))
        self.assertFalse(has_moderator_role(member(roles=(role(name="moderator-helper"),))))
        self.assertFalse(has_moderator_role(member(roles=(role(name="Administrator"),))))
        admin_role = SimpleNamespace(
            id=999,
            name="Trusted",
            permissions=SimpleNamespace(administrator=True),
        )
        self.assertFalse(has_moderator_role(member(roles=(admin_role,))))

    def test_owner_requires_a_real_non_null_guild_owner_id(self):
        self.assertFalse(has_moderator_role(member(7, owner_id=None)))
        self.assertFalse(has_moderator_role(member(7, owner_id=8)))

    def test_configured_ids_are_an_exact_role_allowlist(self):
        configured_id = 123
        with patch("utils.MODERATOR_ROLE_IDS", frozenset({configured_id})), patch(
            "utils.MODERATOR_ROLE_IDS_CONFIGURED", True
        ):
            self.assertTrue(has_moderator_role(member(roles=(role(configured_id),))))
            self.assertFalse(
                has_moderator_role(member(roles=(role(SERVER_MODERATOR_ID),)))
            )
            self.assertFalse(has_moderator_role(member(roles=(role(name="Moderator"),))))
            self.assertFalse(has_moderator_role(member(7, owner_id=7)))

    def test_malformed_configured_ids_fail_closed(self):
        with patch("utils.MODERATOR_ROLE_IDS", frozenset()), patch(
            "utils.MODERATOR_ROLE_IDS_CONFIGURED", True
        ):
            self.assertFalse(
                has_moderator_role(member(roles=(role(SERVER_MODERATOR_ID),)))
            )
            self.assertFalse(has_moderator_role(member(7, owner_id=7)))

    def test_configured_names_replace_default_names_when_ids_are_absent(self):
        with patch("utils.MODERATOR_ROLE_NAMES", ("staff",)), patch(
            "utils.MODERATOR_ROLE_NAMES_CONFIGURED", True
        ):
            self.assertTrue(has_moderator_role(member(roles=(role(name="Staff"),))))
            self.assertFalse(has_moderator_role(member(roles=(role(name="Moderator"),))))
            self.assertFalse(has_moderator_role(member(roles=(role(SERVER_ADMINISTRATOR_ID),))))
            self.assertFalse(has_moderator_role(member(7, owner_id=7)))

    def test_empty_configured_names_grant_nothing(self):
        with patch("utils.MODERATOR_ROLE_NAMES", ()), patch(
            "utils.MODERATOR_ROLE_NAMES_CONFIGURED", True
        ):
            self.assertFalse(has_moderator_role(member(roles=(role(name="Moderator"),))))
            self.assertFalse(
                has_moderator_role(member(roles=(role(SERVER_MODERATOR_ID),)))
            )
            self.assertFalse(has_moderator_role(member(7, owner_id=7)))

    def test_prefix_and_slash_checks_share_the_same_guard(self):
        moderator = member(roles=(role(SERVER_MODERATOR_ID),))
        self.assertTrue(moderator_check(SimpleNamespace(author=moderator)))
        self.assertTrue(moderator_check(SimpleNamespace(user=moderator)))
        self.assertFalse(moderator_check(SimpleNamespace(author=member())))
        self.assertFalse(moderator_check(SimpleNamespace(user=member())))


if __name__ == "__main__":
    unittest.main()
