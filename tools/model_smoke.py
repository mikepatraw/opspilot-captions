"""Optional REAL local Vosk + PCM pipeline smoke; synthetic silence, no devices/files/network."""
import argparse
import io
import json
import sys
from call_captions.worker import deny_network, local_path, transcribe

parser = argparse.ArgumentParser()
parser.add_argument('model', help='Already-extracted trusted local Vosk model directory')
args = parser.parse_args()
model_path = local_path(args.model, directory=True)
sys.addaudithook(deny_network)
from vosk import Model, KaldiRecognizer, SetLogLevel
SetLogLevel(-1)
model = Model(str(model_path))
recognizer = KaldiRecognizer(model, 44100)
events = []
transcribe(io.BytesIO(b'CCPCM01\n' + b'\x00' * (44100 * 4 * 2)), recognizer,
           lambda *event: events.append(event))
assert all(not text for kind, text in events if kind in ('final', 'partial'))
assert not json.loads(recognizer.FinalResult()).get('text')
print('PASS: real local Vosk model, 44100 Hz downmixed PCM, two seconds synthetic silence, no hallucinated text')
print('Not a speech-accuracy, Windows capture, source-isolation or latency test.')
