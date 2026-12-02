import threading

import selector_gui
import weather_audio

# Start the audio player thread
audio_player_thread = threading.Thread(target=weather_audio.audio_player_loop, daemon=True)
audio_player_thread.start()

# Run the selector GUI
selector_gui.run_gui()

# Send the stop event to the audio player thread, and wait for the thread to finish
weather_audio.audio_player_stop_event.set()
audio_player_thread.join()
