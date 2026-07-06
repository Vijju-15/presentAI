"""
app/services/transcription.py
------------------------------
Transcribes student narration audio and maps words to presentation slides.

Project role: Step 5 of the evaluation pipeline — after the student finishes
  recording, the audio is sent here. Whisper transcribes it with word-level
  timestamps, then map_transcript_to_slides() slices the words into per-slide
  chunks using the slide-switch time log recorded by the frontend.

LiteLLM integration: The transcribe_audio() function now delegates to
  get_llm_client().transcribe() which wraps the Groq SDK call for consistency
  with the rest of the LLM layer (rate limiting applied). The Groq SDK is
  used directly inside the client because LiteLLM does not support Groq's
  verbose_json + timestamp_granularities format needed for word-level timing.
"""

from app.llm.client import get_llm_client

_BOUNDARY_BUFFER_SECONDS = 0.5  # Overlap buffer at slide boundaries to avoid word cutoffs


async def transcribe_audio(
    audio_bytes: bytes,
    filename: str,
    session_id: str,
) -> dict:
    """
    Transcribes audio using Groq Whisper with word-level timestamps.

    Delegates to LLMClient.transcribe() which applies rate limiting and uses
    the Groq SDK directly (LiteLLM doesn't support verbose_json + word timestamps).

    Args:
        audio_bytes: raw bytes of the WebM audio file uploaded by the frontend
        filename:    original filename (used for MIME type)
        session_id:  PresentAI session UUID — for rate limiting

    Returns:
        Dict with keys:
            full_text (str):  complete transcript of the recording
            words (list):     [{"word": str, "start": float, "end": float}]
            duration (float): total audio duration in seconds

    Called by: app/api/recording.py after the audio file is uploaded
    """
    return await get_llm_client().transcribe(audio_bytes, filename, session_id)


def map_transcript_to_slides(
    words: list[dict],
    time_log: list[dict],
    total_duration: float,
) -> list[dict]:
    """
    Slices the word-level transcript into per-slide chunks using the time log.

    The frontend records a time log — a list of {slide, start_seconds} pairs
    marking when the student moved to each slide. This function assigns each
    transcribed word to the slide whose time window contains it, with a small
    boundary buffer to handle words spoken exactly at slide transitions.

    Args:
        words:          list of {"word": str, "start": float, "end": float}
                        from Whisper's verbose_json output
        time_log:       list of {"slide": int, "start_seconds": float}
                        recorded by the frontend during the live presentation
        total_duration: total audio duration in seconds — used to extend the
                        last slide's window to capture trailing words

    Returns:
        List of {slide_number, transcript_text, word_count, duration_seconds}
        sorted by slide number (same order as time_log after sorting)

    Called by: app/api/recording.py after transcribe_audio() returns
    """
    if not time_log:
        return []

    sorted_log = sorted(time_log, key=lambda e: e["start_seconds"])
    result: list[dict] = []

    for i, entry in enumerate(sorted_log):
        slide_num = int(entry["slide"])
        # Extend each window by the boundary buffer on both sides
        start = float(entry["start_seconds"]) - _BOUNDARY_BUFFER_SECONDS
        if i + 1 < len(sorted_log):
            end = float(sorted_log[i + 1]["start_seconds"]) + _BOUNDARY_BUFFER_SECONDS
        else:
            # Last slide: capture everything until the end of the recording
            end = total_duration + 1.0

        # Assign words whose time range overlaps this slide's window
        slide_words = [w for w in words if w["end"] > start and w["start"] < end]
        text = " ".join(w["word"].strip() for w in slide_words).strip()

        if slide_words:
            real_start = max(slide_words[0]["start"], float(entry["start_seconds"]))
            real_end = slide_words[-1]["end"]
            duration = max(0.0, real_end - real_start)
        else:
            duration = 0.0

        result.append({
            "slide_number": slide_num,
            "transcript_text": text,
            "word_count": len(slide_words),
            "duration_seconds": round(duration, 2),
        })

    return result
