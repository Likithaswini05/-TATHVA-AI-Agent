import json
import streamlit as st

_GEO_HTML = """
<div class="tathva-geo-wrap">
  <button type="button" id="tathva-geo-btn" class="tathva-geo-btn">
    <span>📍</span>
    <span id="tathva-geo-label">Use Current Location</span>
  </button>
  <div id="tathva-geo-status" class="tathva-geo-status">
    Location is only accessed when you click this button and grant browser permission.
  </div>
</div>
"""

_GEO_CSS = """
.tathva-geo-wrap {
  font-family: 'Poppins', -apple-system, BlinkMacSystemFont, sans-serif;
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.tathva-geo-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 8px;
  padding: 11px 18px;
  border-radius: 10px;
  border: 1.5px solid #087E78;
  background: #087E78;
  color: #FFFFFF;
  font-weight: 600;
  font-size: 14px;
  cursor: pointer;
  transition: all 0.2s ease;
  width: 100%;
}
.tathva-geo-btn:hover:not(:disabled) {
  background: #06635E;
  border-color: #D6A63C;
}
.tathva-geo-btn:disabled {
  opacity: 0.7;
  cursor: wait;
}
.tathva-geo-status {
  font-size: 12px;
  color: #1A1A1A;
  line-height: 1.4;
}
.tathva-geo-status.error {
  color: #8B1E3F;
  font-weight: 500;
}
.tathva-geo-status.ok {
  color: #087E78;
  font-weight: 500;
}
"""

_GEO_JS = """
export default function(component) {
  const { setTriggerValue, parentElement } = component;
  const btn = parentElement.querySelector('#tathva-geo-btn');
  const label = parentElement.querySelector('#tathva-geo-label');
  const statusEl = parentElement.querySelector('#tathva-geo-status');

  if (!btn) return;

  btn.onclick = () => {
    if (!navigator.geolocation) {
      const msg = 'Browser geolocation is not supported. Please use Manual Address Search below.';
      statusEl.textContent = msg;
      statusEl.className = 'tathva-geo-status error';
      setTriggerValue('location', { status: 'error', message: msg, code: 0, ts: Date.now() });
      return;
    }

    btn.disabled = true;
    label.textContent = 'Requesting location permission...';
    statusEl.textContent = 'Waiting for your browser location permission...';
    statusEl.className = 'tathva-geo-status';

    navigator.geolocation.getCurrentPosition(
      (pos) => {
        btn.disabled = false;
        label.textContent = 'Use Current Location';
        const lat = pos.coords.latitude;
        const lon = pos.coords.longitude;
        const accuracy = Math.round(pos.coords.accuracy || 0);
        statusEl.textContent = `Coordinates captured (~${accuracy}m accuracy). Resolving address...`;
        statusEl.className = 'tathva-geo-status ok';
        setTriggerValue('location', {
          status: 'ok',
          lat,
          lon,
          accuracy,
          ts: Date.now()
        });
      },
      (err) => {
        btn.disabled = false;
        label.textContent = 'Use Current Location';
        let msg = 'Could not detect location. Please search or enter your address manually.';
        if (err && err.code === 1) {
          msg = 'Location permission denied. Please allow location access in your browser or enter your address manually.';
        } else if (err && err.code === 2) {
          msg = 'Location information is unavailable. Try manual address search.';
        } else if (err && err.code === 3) {
          msg = 'Location request timed out. Please try again or use manual search.';
        }
        statusEl.textContent = msg;
        statusEl.className = 'tathva-geo-status error';
        setTriggerValue('location', {
          status: 'error',
          message: msg,
          code: err ? err.code : -1,
          ts: Date.now()
        });
      },
      { enableHighAccuracy: true, timeout: 12000, maximumAge: 0 }
    );
  };
}
"""

_SPEECH_HTML = """
<div class="tathva-speech-wrap">
  <div class="tathva-speech-row">
    <button type="button" id="tathva-mic-btn" class="tathva-mic-btn">
      <span id="tathva-mic-dot" class="tathva-dot"></span>
      <span id="tathva-mic-label">🎙️ Tap to Speak Live</span>
    </button>
    <select id="tathva-lang-select" class="tathva-lang-select" aria-label="Speech language">
      <option value="en-IN">English / Tenglish / Hinglish (India)</option>
      <option value="te-IN">తెలుగు (Telugu)</option>
      <option value="hi-IN">हिन्दी / Hinglish</option>
    </select>
  </div>
  <div id="tathva-speech-status" class="tathva-speech-status">
    Mic Status: Ready — microphone only activates when you click Tap to Speak Live (no continuous recording).
  </div>
</div>
"""

_SPEECH_CSS = """
.tathva-speech-wrap {
  font-family: 'Poppins', -apple-system, BlinkMacSystemFont, sans-serif;
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.tathva-speech-row {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  align-items: center;
}
.tathva-mic-btn {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  padding: 11px 18px;
  border-radius: 10px;
  border: 1.5px solid #6D1748;
  background: linear-gradient(90deg, #6D1748, #E94E91);
  color: #FFFFFF;
  font-weight: 600;
  font-size: 14px;
  cursor: pointer;
  transition: transform 0.15s ease, box-shadow 0.15s ease;
}
.tathva-mic-btn:hover {
  box-shadow: 0 4px 12px rgba(109, 23, 72, 0.28);
}
.tathva-mic-btn.listening {
  background: #087E78;
  border-color: #D6A63C;
}
.tathva-dot {
  width: 9px;
  height: 9px;
  border-radius: 50%;
  background: #D6A63C;
  display: none;
}
.tathva-mic-btn.listening .tathva-dot {
  display: inline-block;
  background: #FFE082;
  animation: tathvaPulse 1s infinite;
}
@keyframes tathvaPulse {
  0% { transform: scale(0.9); opacity: 0.7; }
  50% { transform: scale(1.35); opacity: 1; }
  100% { transform: scale(0.9); opacity: 0.7; }
}
.tathva-lang-select {
  padding: 10px 12px;
  border-radius: 10px;
  border: 1.5px solid #D6A63C;
  background: #FFFDF9;
  color: #000000;
  font-size: 13px;
  font-weight: 500;
}
.tathva-speech-status {
  font-size: 12.5px;
  color: #000000;
  background: #FAF6F0;
  border-left: 3px solid #D6A63C;
  padding: 6px 10px;
  border-radius: 6px;
}
"""

_SPEECH_JS = """
export default function(component) {
  const { setTriggerValue, parentElement } = component;
  const btn = parentElement.querySelector('#tathva-mic-btn');
  const label = parentElement.querySelector('#tathva-mic-label');
  const langSelect = parentElement.querySelector('#tathva-lang-select');
  const statusEl = parentElement.querySelector('#tathva-speech-status');

  if (!btn) return;

  const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
  let recognition = null;
  let isListening = false;

  if (!SpeechRecognition) {
    btn.disabled = true;
    btn.style.opacity = '0.6';
    statusEl.textContent = 'Live browser dictation is unavailable in this browser. Use the Audio Recorder below (supports Telugu, English & Hinglish via Groq Whisper).';
    return;
  }

  btn.onclick = () => {
    if (isListening && recognition) {
      recognition.stop();
      return;
    }

    recognition = new SpeechRecognition();
    recognition.lang = langSelect.value || 'en-IN';
    recognition.interimResults = true;
    recognition.maxAlternatives = 1;
    recognition.continuous = false;

    let finalTranscript = '';
    statusEl.textContent = 'Requesting microphone permission...';

    recognition.onstart = () => {
      isListening = true;
      btn.classList.add('listening');
      label.textContent = 'Recording... (Tap to Stop)';
      statusEl.textContent = `Listening in ${langSelect.options[langSelect.selectedIndex].text}... Speak now.`;
    };

    recognition.onresult = (event) => {
      let interim = '';
      for (let i = event.resultIndex; i < event.results.length; i++) {
        const res = event.results[i];
        if (res.isFinal) {
          finalTranscript += res[0].transcript;
        } else {
          interim += res[0].transcript;
        }
      }
      const preview = (finalTranscript || interim).trim();
      if (preview) {
        statusEl.textContent = `Heard: "${preview}"`;
      }
    };

    recognition.onerror = (event) => {
      isListening = false;
      btn.classList.remove('listening');
      label.textContent = '🎙️ Tap to Speak Live';
      const errCode = event && event.error ? event.error : 'unknown';
      let msg = `Microphone error (${errCode}). You can use the Audio Recorder or text chat below.`;
      if (errCode === 'not-allowed' || errCode === 'service-not-allowed') {
        msg = 'Microphone permission denied. Allow mic access in browser settings or use text chat below.';
      } else if (errCode === 'no-speech') {
        msg = 'No speech detected. Please speak clearly and try again.';
      }
      statusEl.textContent = msg;
    };

    recognition.onend = () => {
      isListening = false;
      btn.classList.remove('listening');
      label.textContent = '🎙️ Tap to Speak Live';
      const cleaned = finalTranscript.trim();
      if (cleaned) {
        statusEl.textContent = `Sent: "${cleaned}"`;
        setTriggerValue('speech', {
          text: cleaned,
          lang: recognition.lang,
          ts: Date.now()
        });
      }
    };

    try {
      recognition.start();
    } catch (e) {
      statusEl.textContent = 'Could not start microphone. Use the Audio Recorder or text chat below.';
    }
  };

  return () => {
    if (recognition && isListening) {
      try { recognition.stop(); } catch (_) {}
    }
  };
}
"""

_TTS_HTML = """
<div class="tathva-tts-wrap">
  <button type="button" id="tathva-tts-play" class="tathva-tts-btn play">🔊 Speak Reply</button>
  <button type="button" id="tathva-tts-stop" class="tathva-tts-btn stop">⏹️ Stop Speaking</button>
  <span id="tathva-tts-status" class="tathva-tts-status">Voice Output: Ready</span>
</div>
"""

_TTS_CSS = """
.tathva-tts-wrap {
  font-family: 'Poppins', -apple-system, BlinkMacSystemFont, sans-serif;
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
  padding: 6px 0;
}
.tathva-tts-btn {
  padding: 8px 14px;
  border-radius: 9px;
  font-size: 13px;
  font-weight: 600;
  cursor: pointer;
  border: 1.5px solid #D6A63C;
}
.tathva-tts-btn.play {
  background: #087E78;
  color: #FFFFFF;
}
.tathva-tts-btn.stop {
  background: #FFFDF9;
  color: #6D1748;
  border-color: #6D1748;
}
.tathva-tts-status {
  font-size: 12px;
  color: #000000;
}
"""

_TTS_JS = """
export default function(component) {
  const { data, parentElement } = component;
  const playBtn = parentElement.querySelector('#tathva-tts-play');
  const stopBtn = parentElement.querySelector('#tathva-tts-stop');
  const statusEl = parentElement.querySelector('#tathva-tts-status');

  let payload = { text: '', muted: true, auto_play: false, lang: 'en-IN', speak_id: '' };
  try {
    if (typeof data === 'string') payload = JSON.parse(data);
    else if (data && typeof data === 'object') payload = data;
  } catch (_) {}

  const synth = window.speechSynthesis;
  if (!synth) {
    if (playBtn) playBtn.disabled = true;
    if (stopBtn) stopBtn.disabled = true;
    statusEl.textContent = 'Voice synthesis unavailable in this browser (text replies always shown).';
    return;
  }

  function speakNow() {
    if (payload.muted) {
      synth.cancel();
      statusEl.textContent = 'Voice Output: Muted';
      return;
    }
    const txt = (payload.text || '').replace(/[*#`|_]/g, ' ').trim();
    if (!txt) {
      statusEl.textContent = 'Voice Output: No message to speak yet.';
      return;
    }
    synth.cancel();
    const utter = new SpeechSynthesisUtterance(txt.slice(0, 800));
    utter.lang = payload.lang || (/[\u0C00-\u0C7F]/.test(txt) ? 'te-IN' : 'en-IN');
    utter.rate = 0.98;
    utter.onstart = () => { statusEl.textContent = 'Voice Output: Speaking...'; };
    utter.onend = () => { statusEl.textContent = 'Voice Output: Done'; };
    utter.onerror = () => { statusEl.textContent = 'Voice Output: Idle'; };
    synth.speak(utter);
  }

  if (playBtn) {
    playBtn.onclick = () => {
      if (payload.muted) {
        statusEl.textContent = 'Voice is muted — unmute to listen.';
        return;
      }
      speakNow();
    };
  }
  if (stopBtn) {
    stopBtn.onclick = () => {
      synth.cancel();
      statusEl.textContent = 'Voice Output: Stopped';
    };
  }

  if (payload.muted) {
    synth.cancel();
    statusEl.textContent = 'Voice Output: Muted';
  } else if (payload.auto_play && payload.speak_id && window.__tathvaLastSpokenId !== payload.speak_id) {
    window.__tathvaLastSpokenId = payload.speak_id;
    speakNow();
  }

  return () => {
    try { synth.cancel(); } catch (_) {}
  };
}
"""

_geo_component = st.components.v2.component(
    "tathva_geolocation_v1",
    html=_GEO_HTML,
    css=_GEO_CSS,
    js=_GEO_JS,
)

_speech_component = st.components.v2.component(
    "tathva_live_speech_v1",
    html=_SPEECH_HTML,
    css=_SPEECH_CSS,
    js=_SPEECH_JS,
)

_tts_component = st.components.v2.component(
    "tathva_voice_tts_v1",
    html=_TTS_HTML,
    css=_TTS_CSS,
    js=_TTS_JS,
)


def render_geolocation_button(key="checkout_geo"):
    """Render the permission-gated browser geolocation button."""
    return _geo_component(key=key, on_location_change=lambda: None)


def render_live_speech_button(key="voice_live_speech"):
    """Render the live Telugu/English/Hinglish browser speech recognition widget."""
    return _speech_component(key=key, on_speech_change=lambda: None)


def render_voice_speaker(text, muted=False, auto_play=False, lang="en-IN", speak_id="", key="voice_tts"):
    """Render browser speech synthesis controls with Speak Reply and Stop Speaking."""
    payload = json.dumps(
        {
            "text": text or "",
            "muted": bool(muted),
            "auto_play": bool(auto_play),
            "lang": lang,
            "speak_id": speak_id,
        }
    )
    return _tts_component(data=payload, key=key)
