# Weather Data Synth

This project is a synthesizer that uses the year's weather data as the waveform for the synthesizer. Pick some coordinates and then use the computer keyboard as a musical keyboard. Have fun!

## Setup

(Just required for linux; mac/windows should already have support)

```bash
sudo apt install libportaudio2 python3-tk
```

Then,

```bash
pipenv install
```

## Usage

```bash
pipenv run python run_synth.py
```

## License

MIT license, except for:
 - weather data is by [Open-Meteo](https://open-meteo.com/) (CC BY 4.0)
 - planet images are by Anto80 @elbloco80 from [here](http://anto80.itch.io/pixelart-planets-free), see license there
