import _thread
from MidiTweaker import MidiTweaker

midiTweaker = MidiTweaker()
_thread.start_new_thread(midiTweaker.runLoop,())
