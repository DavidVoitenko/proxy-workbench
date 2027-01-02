// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.voice;

import android.media.AudioFormat;
import android.speech.tts.SynthesisCallback;
import android.speech.tts.SynthesisRequest;
import android.speech.tts.TextToSpeech;
import android.speech.tts.TextToSpeechService;
import android.util.Log;

/** The voice of Android for a test: it writes down what a screen reader tells it to say, and is silent. */
public final class Voice extends TextToSpeechService {
    private static final int RATE = 16000;

    @Override protected int onIsLanguageAvailable(String language, String country, String variant) { return TextToSpeech.LANG_COUNTRY_AVAILABLE; }
    @Override protected int onLoadLanguage(String language, String country, String variant) { return TextToSpeech.LANG_COUNTRY_AVAILABLE; }
    @Override protected String[] onGetLanguage() { return new String[]{"rus", "RUS", ""}; }
    @Override protected void onStop() { }

    @Override protected void onSynthesizeText(SynthesisRequest request, SynthesisCallback callback) {
        Log.i("PwbVoice", String.valueOf(request.getCharSequenceText()).replace('\n', ' '));
        callback.start(RATE, AudioFormat.ENCODING_PCM_16BIT, 1);
        byte[] silence = new byte[RATE / 50 * 2];
        callback.audioAvailable(silence, 0, silence.length);
        callback.done();
    }
}
