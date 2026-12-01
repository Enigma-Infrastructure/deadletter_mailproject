import logging
from allauth.socialaccount.signals import social_account_added, social_account_updated
from django.dispatch import receiver

logger = logging.getLogger(__name__)


def _sync_discord_profile(sociallogin) -> None:
    account = sociallogin.account
    if account.provider != "discord":
        return

    user = sociallogin.user
    discord_uid = str(account.uid or "").strip()
    if discord_uid and getattr(user, "discord_id", "") != discord_uid:
        user.discord_id = discord_uid
        user.save(update_fields=["discord_id"])
        logger.info("Linked Discord ID %s to user %s", discord_uid, user.username)


@receiver(social_account_added)
def on_social_account_added(request, sociallogin, **kwargs):
    _sync_discord_profile(sociallogin)


@receiver(social_account_updated)
def on_social_account_updated(request, sociallogin, **kwargs):
    _sync_discord_profile(sociallogin)