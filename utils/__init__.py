import os


# Verified moderation roles in the bot's Discord guild.
DEFAULT_MODERATOR_ROLE_IDS = frozenset(
    {
        1389425405651587102,  # Server Administrator
        1389425413016518799,  # Server Moderator
        1389425428598489089,  # Game Master
    }
)
DEFAULT_MODERATOR_ROLE_NAMES = ("moderator", "mod", "mods", "moderators")


_configured_role_ids = os.getenv("MODERATOR_ROLE_IDS")
_configured_role_names = os.getenv("MODERATOR_ROLE_NAMES")
MODERATOR_ROLE_IDS_CONFIGURED = _configured_role_ids is not None
MODERATOR_ROLE_NAMES_CONFIGURED = _configured_role_names is not None
MODERATOR_ROLE_IDS = frozenset(
    int(role_id.strip())
    for role_id in (_configured_role_ids or "").split(",")
    if role_id.strip().isdigit()
)
MODERATOR_ROLE_NAMES = tuple(
    role_name.strip().casefold()
    for role_name in (
        _configured_role_names
        if _configured_role_names is not None
        else ",".join(DEFAULT_MODERATOR_ROLE_NAMES)
    ).split(",")
    if role_name.strip()
)


def has_moderator_role(member):
    """Return whether *member* can manage missions and bounties.

    Explicit role-ID configuration is an exact allowlist. Explicit role-name
    configuration is a name-only policy. With neither configured, the guild
    owner, verified role IDs, and default names are accepted. No Discord
    administrator permission or role-name similarity is used here.
    """
    if member is None:
        return False

    roles = getattr(member, "roles", ())
    if MODERATOR_ROLE_IDS_CONFIGURED:
        return any(
            getattr(role, "id", None) in MODERATOR_ROLE_IDS for role in roles
        )
    if MODERATOR_ROLE_NAMES_CONFIGURED:
        return any(
            str(getattr(role, "name", "")).casefold() in MODERATOR_ROLE_NAMES
            for role in roles
        )

    guild = getattr(member, "guild", None)
    owner_id = getattr(guild, "owner_id", None)
    member_id = getattr(member, "id", None)
    if owner_id is not None and member_id is not None and member_id == owner_id:
        return True

    return any(
        getattr(role, "id", None) in DEFAULT_MODERATOR_ROLE_IDS
        or str(getattr(role, "name", "")).casefold() in MODERATOR_ROLE_NAMES
        for role in roles
    )


def moderator_check(ctx_or_interaction):
    """Shared check for prefix, hybrid, and application commands."""
    member = getattr(ctx_or_interaction, "user", None)
    if member is None:
        member = getattr(ctx_or_interaction, "author", None)
    return has_moderator_role(member)
