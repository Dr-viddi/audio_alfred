import pytest

from audio_alfred.failures import explain, is_blocked, is_unavailable, needs_login


@pytest.mark.parametrize("message", [
    "Video unavailable. This video is not available",
    "Video unavailable. The uploader has not made this video available in your country",
    "Video unavailable. This video is no longer available because the YouTube account associated with "
    "this video has been terminated.",
    "Private video. Sign in if you've been granted access to this video",
    "This video has been removed by the uploader",
])
def test_unavailable(message):
    assert is_unavailable(message)
    assert explain(message).startswith("YouTube zeigt dieses Video nicht mehr")


@pytest.mark.parametrize("message", [
    "Requested format is not available. Use --list-formats for a list of available formats",  # yt-dlp veraltet
    "Video unavailable. This content isn't available, try again later",  # ausgebremst
    "Sign in to confirm you’re not a bot",
    "HTTP Error 500: Internal Server Error",
    "[Errno 28] No space left on device",
])
def test_not_the_videos_fault(message):
    assert not is_unavailable(message)


def test_blocked_and_login():
    assert is_blocked("Video unavailable. This content isn't available, try again later")
    assert needs_login("Sign in to confirm your age") and not is_blocked("Sign in to confirm your age")
