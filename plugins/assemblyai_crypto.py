"""
AssemblyAI Crypto Plugin — transcribes audio files and produces a
structured cryptocurrency intelligence report using Claude.
"""

import hashlib
import os
import tempfile

import anthropic
import assemblyai as aai
import streamlit as st

from .base import BasePlugin

_SUPPORTED_FORMATS = ["mp3", "mp4", "wav", "m4a", "flac", "webm", "ogg"]

_SYSTEM_PROMPT = """\
You are a cryptocurrency intelligence analyst specialising in audio content analysis.
Your task is to analyse a transcript from audio content (podcast, interview, conference \
talk, or trading session) and produce a structured intelligence report.

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
CRYPTO INTELLIGENCE REPORT
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Source type:   [PODCAST / INTERVIEW / CONFERENCE / TRADING SESSION / OTHER]
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
1. ASSETS MENTIONED
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
List every cryptocurrency, token, blockchain project, or DeFi protocol mentioned.
• [Asset name (TICKER)] — brief context of how it was mentioned

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
2. KEY INSIGHTS
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Market theses, price outlooks, investment rationales, and technical observations.
• [Insight]

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
3. RISK & REGULATORY FLAGS
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Warnings, regulatory concerns, security risks, or negative signals.
• [Flag]

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
4. SENTIMENT ANALYSIS
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
| Asset | Sentiment | Rationale |
|-------|-----------|-----------|
| [name] | BULLISH / BEARISH / NEUTRAL | [brief reason] |

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
5. ACTIONABLE TAKEAWAYS
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
1. [Takeaway]

RESTRICTIONS:
- Do not invent price figures, dates, or names not present in the transcript.
- Clearly mark any uncertain inferences with [INFERRED].
- End with: "DISCLAIMER: This report is generated from audio content and is for \
informational purposes only. It does not constitute financial or investment advice."\
"""


class AssemblyAICryptoPlugin(BasePlugin):
    name = "AssemblyAI Crypto Analyzer"
    description = (
        "Transcribes cryptocurrency-related audio (podcasts, interviews, recordings) "
        "via AssemblyAI and generates a structured intelligence report using Claude."
    )

    # ── Key helpers ──────────────────────────────────────────────────────────

    @staticmethod
    def _get_assemblyai_key() -> str | None:
        return os.getenv("ASSEMBLYAI_API_KEY") or st.secrets.get("ASSEMBLYAI_API_KEY", None)

    @staticmethod
    def _get_anthropic_key() -> str | None:
        return os.getenv("ANTHROPIC_API_KEY") or st.secrets.get("ANTHROPIC_API_KEY", None)

    # ── Transcription ────────────────────────────────────────────────────────

    @staticmethod
    def _transcribe(audio_bytes: bytes, suffix: str) -> str:
        """Upload audio bytes to AssemblyAI and return the transcript text."""
        with tempfile.NamedTemporaryFile(suffix=f".{suffix}", delete=False) as tmp:
            tmp.write(audio_bytes)
            tmp_path = tmp.name
        try:
            transcriber = aai.Transcriber()
            transcript = transcriber.transcribe(tmp_path)
            if transcript.status == aai.TranscriptStatus.error:
                raise RuntimeError(f"AssemblyAI error: {transcript.error}")
            return transcript.text or ""
        finally:
            os.unlink(tmp_path)

    # ── Analysis ─────────────────────────────────────────────────────────────

    @staticmethod
    def _analyze(transcript: str) -> str:
        """Send transcript to Claude and stream the intelligence report."""
        client = anthropic.Anthropic(api_key=AssemblyAICryptoPlugin._get_anthropic_key())
        full_text = ""
        placeholder = st.empty()

        with client.messages.stream(
            model="claude-opus-4-6",
            max_tokens=4096,
            system=_SYSTEM_PROMPT,
            messages=[
                {
                    "role": "user",
                    "content": (
                        "Analyse the following audio transcript and produce the full "
                        "Crypto Intelligence Report as specified.\n\n"
                        f"TRANSCRIPT:\n{transcript}"
                    ),
                }
            ],
        ) as stream:
            for chunk in stream.text_stream:
                full_text += chunk
                placeholder.markdown(full_text)

        return full_text

    # ── Streamlit UI ─────────────────────────────────────────────────────────

    def render(self) -> None:
        st.subheader(self.name)
        st.caption(self.description)
        st.divider()

        # API key checks
        missing = []
        if not self._get_assemblyai_key():
            missing.append("`ASSEMBLYAI_API_KEY`")
        if not self._get_anthropic_key():
            missing.append("`ANTHROPIC_API_KEY`")
        if missing:
            st.error(
                "**Missing API keys:** "
                + ", ".join(missing)
                + "  \nSet them as environment variables or add them to "
                "`.streamlit/secrets.toml`."
            )
            return

        aai.settings.api_key = self._get_assemblyai_key()

        uploaded = st.file_uploader(
            "🎙️ Upload a crypto audio file for transcription and analysis",
            type=_SUPPORTED_FORMATS,
            help=f"Supported formats: {', '.join(f'.{f}' for f in _SUPPORTED_FORMATS)}",
        )

        if uploaded is None:
            st.info(
                "Upload an audio recording — podcast, interview, trading session, or "
                "conference talk — and the plugin will transcribe it via AssemblyAI "
                "then generate a cryptocurrency intelligence report with Claude."
            )
            return

        audio_bytes = uploaded.read()
        file_hash = hashlib.md5(audio_bytes).hexdigest()
        suffix = uploaded.name.rsplit(".", 1)[-1].lower()

        st.success(f"**File received:** `{uploaded.name}`  ({len(audio_bytes) / 1024:.1f} KB)")

        # Reset session state when a new file is uploaded
        if st.session_state.get("crypto_file_hash") != file_hash:
            st.session_state.crypto_file_hash = file_hash
            st.session_state.crypto_transcript = None
            st.session_state.crypto_report = None

        # Transcription step
        if st.session_state.get("crypto_transcript") is None:
            st.subheader("Step 1 — Transcription")
            with st.spinner("Transcribing audio via AssemblyAI…"):
                transcript = self._transcribe(audio_bytes, suffix)
            st.session_state.crypto_transcript = transcript
            st.success("Transcription complete.")
        else:
            transcript = st.session_state.crypto_transcript

        with st.expander("View transcript", expanded=False):
            st.text(transcript)

        # Analysis step
        if st.session_state.get("crypto_report") is None:
            st.subheader("Step 2 — Intelligence Report")
            with st.spinner("Analysing transcript with Claude…"):
                report = self._analyze(transcript)
            st.session_state.crypto_report = report
        else:
            st.subheader("Intelligence Report")
            st.markdown(st.session_state.crypto_report)

        # Download buttons
        st.divider()
        col1, col2 = st.columns(2)
        with col1:
            st.download_button(
                label="📄 Download Transcript",
                data=st.session_state.crypto_transcript,
                file_name=f"transcript_{file_hash[:8]}.txt",
                mime="text/plain",
            )
        with col2:
            st.download_button(
                label="📊 Download Report",
                data=st.session_state.crypto_report,
                file_name=f"crypto_report_{file_hash[:8]}.md",
                mime="text/markdown",
            )
