"""Listens for "Hey Jarvis" entirely on this PC. No audio is saved or sent anywhere."""
import logging
import queue
import threading
import time

MODEL = "hey_jarvis_v0.1"
RATE, FRAME = 16000, 1280  # 80 ms
THRESHOLD, COOLDOWN = 0.6, 2.0


class WakeListener:
    def __init__(self, on_wake, on_status, enabled=True):
        self.on_wake, self.on_status = on_wake, on_status
        self.enabled = threading.Event()
        if enabled:
            self.enabled.set()
        self.working = False
        self._report = None

    def start(self):
        threading.Thread(target=self._run, daemon=True).start()

    def set_enabled(self, on: bool):
        self.enabled.set() if on else self.enabled.clear()
        self._status(self.working and on)

    def _status(self, working):
        self.working = working
        report = (self.enabled.is_set(), working)
        if report != self._report:
            self._report = report
            self.on_status()

    def _run(self):
        try:
            import sounddevice
            from openwakeword.model import Model
            model = Model(wakeword_models=[MODEL], inference_framework="onnx")
        except Exception:
            logging.exception("wake word engine could not start")
            return self._status(False)
        while True:
            self.enabled.wait()
            try:
                self._listen(sounddevice, model)
            except Exception as error:  # unplugged microphone, resume from sleep
                if self.working:
                    logging.warning("microphone lost, retrying: %r", error)
                self._status(False)
                time.sleep(5)
                try:
                    sounddevice._terminate()
                    sounddevice._initialize()  # rescan audio devices
                except Exception:
                    logging.exception("audio rescan failed")

    def _listen(self, sounddevice, model):
        frames, last = queue.Queue(maxsize=50), 0.0

        def collect(data, count, timing, status):
            try:
                frames.put_nowait(data[:, 0].copy())
            except queue.Full:
                pass

        model.reset()
        with sounddevice.InputStream(samplerate=RATE, channels=1, dtype="int16",
                                     blocksize=FRAME, callback=collect):
            while self.enabled.is_set():
                score = float(model.predict(frames.get(timeout=5))[MODEL])
                self._status(True)
                if score >= THRESHOLD and time.monotonic() - last > COOLDOWN:
                    last = time.monotonic()
                    model.reset()
                    try:
                        self.on_wake()
                    except Exception:
                        logging.exception("wake handler failed")
        self._status(False)
