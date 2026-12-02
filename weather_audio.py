import queue
import threading

import numpy as np
import openmeteo_requests
import requests_cache
import sounddevice as sd
from pynput import keyboard
from scipy import signal

cache_session = requests_cache.CachedSession(".cache", expire_after=3600)
openmeteo_client = openmeteo_requests.Client(session=cache_session)
url = "https://archive-api.open-meteo.com/v1/archive"


def get_weather_data(latitude, longitude, year):
    params = {
        "latitude": latitude,
        "longitude": longitude,
        "start_date": f"{year}-01-01",
        "end_date": f"{year}-12-31",
        "hourly": ["temperature_2m"],
    }

    responses = openmeteo_client.weather_api(url, params=params)

    return responses[0].Hourly().Variables(0).ValuesAsNumpy().copy()


SAMPLE_RATE_HZ = 44100
KEY_TO_NOTE_INDEX = {
    "a": 0,
    "s": 1,
    "d": 2,
    "f": 3,
    "g": 4,
    "h": 5,
    "j": 6,
    "k": 7,
    "l": 8,
    "z": 9,
    "x": 10,
    "c": 11,
    "v": 12,
    "b": 13,
    "n": 14,
    "m": 15,
}
NOTE_FREQUENCIES_HZ = [
    220.00,
    246.94,
    261.63,
    293.66,
    329.63,
    349.23,
    392.00,
    440.00,
    493.88,
    523.25,
    587.33,
    659.26,
    698.46,
    783.99,
    880.00,
]

# lock for the waveform data in note_waveforms
waveform_lock = threading.Lock()
note_waveforms = []


def set_waveforms(latitude, longitude):
    data = get_weather_data(latitude, longitude, 2025)

    # Deskew so that the waveform can be looped without jumps
    yearly_delta = data[-1] - data[0]
    for index in range(len(data)):
        data[index] = data[index] - yearly_delta * index / len(data)

    # Remove DC
    data = data - np.mean(data)

    # Normalize and scale
    amplitude = 0.2
    data = data * amplitude / np.max(np.abs(data))

    def synthesize_audio(new_frequency_hz):
        sample_rate_hz_to_get_new_frequency = new_frequency_hz * len(data)

        # Use fourier resampling to go from sample_rate_hz_to_get_new_frequency to sample_rate_hz
        target_num_samples = int(len(data) * SAMPLE_RATE_HZ / sample_rate_hz_to_get_new_frequency)
        resampled_data = signal.resample(data, target_num_samples)
        cycles = int(50 * new_frequency_hz / 220)
        return np.concatenate([resampled_data] * cycles)

    with waveform_lock:
        note_waveforms.clear()
        for note_frequency_hz in NOTE_FREQUENCIES_HZ:
            note_waveforms.append(synthesize_audio(note_frequency_hz))


# new york city
latitude = 40.7128
longitude = -74.0060

set_waveforms(latitude, longitude)

key_queue = queue.Queue()


def on_press(key):
    key_queue.put(key)


listener = keyboard.Listener(on_press=on_press)
listener.start()

active_notes = []


def audio_callback(outdata, frame_count, time_data, status):
    outdata.fill(0)
    finished_indices = []
    for i, note in enumerate(active_notes):
        # get the next chunk of audio for the given note
        chunk = note["samples"][note["sample_index"] : note["sample_index"] + frame_count]
        # reshape into [[...]]
        outdata[: len(chunk)] += chunk.reshape(-1, 1)
        note["sample_index"] += len(chunk)
        if note["sample_index"] >= len(note["samples"]):
            finished_indices.append(i)
    for i in reversed(finished_indices):
        active_notes.pop(i)


audio_player_stop_event = threading.Event()


def audio_player_loop():
    # Continuously add audio clips to the output stream
    with sd.OutputStream(samplerate=SAMPLE_RATE_HZ, channels=1, callback=audio_callback):
        while not audio_player_stop_event.is_set():
            try:
                keypress = key_queue.get(timeout=0.05)
            except queue.Empty:
                continue
            key = getattr(keypress, "char", None)
            if key in list(KEY_TO_NOTE_INDEX.keys()):
                with waveform_lock:
                    active_notes.append({"samples": note_waveforms[KEY_TO_NOTE_INDEX[key]], "sample_index": 0})
