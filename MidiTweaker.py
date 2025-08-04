from machine import UART, Pin
from ubinascii import hexlify


class MidiTweaker:

    def __init__(self):
        self.pinPedal = Pin(2, Pin.IN, Pin.PULL_UP)
        self.currentPedalState = 1
        self.currentMidiChannel = 7
        self.octaveShift = [0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0]
        self.transpose = [0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0]
        #
        # Interesting SEQTRAK controller parameters:
        #   0x07    track volume
        #   0x0A    track pan
        #   0x49    attack
        #   0x4B    decay
        #   0x4A    cutoff
        #   0x47    resonance
        #   0x5B    rev send
        #   0x5E    delay send
        #   0x14    EQ high
        #   0x15    EQ low
        #
        self.controllerMap = {
            0x01: 0x5B,  # modulation -> rev send
            # rotary knobs
            0x07: 0x07,  # volume
            0xA1: 0x4A,  # cutoff
            0x47: 0x47,  # resonance
            0x4C: 0x15,  # EQ low
            0x4D: 0x14,  # EQ high
            0x5D: 0x5E,  # delay send
            0x49: 0x49,  # attack
            0x4B: 0x4B,  # decay
        }
        self.duringTranspose = False
        self.uart = UART(1, 31250, timeout=20, invert=0)

    def handlePad(self, inbuf):
        if inbuf[1] == 0x24 or inbuf[1] == 0x25 or inbuf[1] == 0x26 or inbuf[1] == 0x27:
            return self.handleMidiChannelPad(inbuf)
        if inbuf[1] == 0x33 and inbuf[2] >= 20:
            return self.shiftOctave(1)
        if inbuf[1] == 0x2F and inbuf[2] >= 20:
            return self.shiftOctave(-1)
        if inbuf[1] == 0x2C or inbuf[1] == 0x2D:
            return
        if inbuf[1] == 0x2E:
            self.duringTranspose = True if inbuf[2] > 0 else False
            return

        self.handleDrumPad(inbuf)

    def shiftOctave(self, direction):
        newOctaveShift = self.octaveShift[self.currentMidiChannel] + direction
        if newOctaveShift < -2 or newOctaveShift > 2:
            return
        self.sendAllNotesOff()
        self.octaveShift[self.currentMidiChannel] = newOctaveShift

    def sendAllNotesOff(self):
        outbuf = bytearray(3)
        outbuf[0] = 0xB0 | self.currentMidiChannel
        outbuf[1] = 123
        outbuf[2] = 0
        self.uart.write(outbuf)

    def handleMidiChannelPad(self, inbuf):
        if inbuf[2] < 20:
            return
        if inbuf[1] == 0x24:
            return self.setMidiChannel(7)
        if inbuf[1] == 0x25:
            return self.setMidiChannel(8)
        if inbuf[1] == 0x26:
            return self.setMidiChannel(9)
        if inbuf[1] == 0x27:
            return self.setMidiChannel(10)

    def handleDrumPad(self, inbuf):
        if inbuf[1] == 0x28:
            return self.sendNote(0, 0x3C, inbuf[2])
        if inbuf[1] == 0x29:
            return self.sendNote(1, 0x3C, inbuf[2])
        if inbuf[1] == 0x2A:
            return self.sendNote(2, 0x3C, inbuf[2])
        if inbuf[1] == 0x2B:
            return self.sendNote(3, 0x3C, inbuf[2])
        if inbuf[1] == 0x30:
            return self.sendNote(4, 0x3C, inbuf[2])
        if inbuf[1] == 0x31:
            return self.sendNote(5, 0x3C, inbuf[2])
        if inbuf[1] == 0x32:
            return self.sendNote(6, 0x3C, inbuf[2])
        return

    def sendNote(self, channel, note, velocity):
        if note < 0 or note > 127:
            return
        outbuf = bytearray(3)
        noteCmd = 0x90 if velocity > 0 else 0x80
        outbuf[0] = noteCmd | channel
        outbuf[1] = note
        outbuf[2] = velocity
        self.uart.write(outbuf)
        return

    def sendController(self, controllerNumber, value):
        outbuf = bytearray(3)
        outbuf[0] = 0xB0 | self.currentMidiChannel
        outbuf[1] = controllerNumber & 0x7F
        outbuf[2] = value & 0x7F
        self.uart.write(outbuf)

    def handleController(self, inbuf):
        outbuf = bytearray(inbuf)
        outbuf[0] |= self.currentMidiChannel
        if outbuf[1] in self.controllerMap:
            remap = self.controllerMap[outbuf[1]]
            if remap == 0xFF:
                return
            outbuf[1] = remap
        self.uart.write(outbuf)

    def handleNotes(self, inbuf):
        if self.duringTranspose == True:
            if inbuf[0] == 0x80:
                self.transpose[self.currentMidiChannel] = inbuf[1] - 0x3C
                self.duringTranspose = False
            return
        outbuf = bytearray(inbuf)
        if inbuf[0] == 0x90 or inbuf[0] == 0x80:
            note = (
                inbuf[1]
                + (self.octaveShift[self.currentMidiChannel] * 12)
                + self.transpose[self.currentMidiChannel]
            )
            if note < 0 or note > 127:
                return
            outbuf[1] = note
        outbuf[0] |= self.currentMidiChannel
        self.uart.write(outbuf)

    def handlePitchBend(self, inbuf):
        outbuf = bytearray(inbuf)
        outbuf[0] |= self.currentMidiChannel
        self.uart.write(outbuf)

    def setMidiChannel(self, channel):
        self.currentMidiChannel = channel

    def runLoop(self):
        print("starting loop")
        while True:

            inbuf = self.uart.read(3)
            if inbuf == None:
                pedalValue = self.pinPedal.value()
                if pedalValue != self.currentPedalState:
                    self.currentPedalState = pedalValue
                    print("pedal {0}".format(self.currentPedalState))
                    self.sendController(64, 127 if pedalValue == 0 else 0)
                continue
            # print(hexlify(inbuf))
            if inbuf[0] == 0x99:
                self.handlePad(inbuf)
                continue
            if inbuf[0] == 0xB0:
                self.handleController(inbuf)
                continue
            if inbuf[0] == 0xE0:
                self.handlePitchBend(inbuf)
                continue
            if inbuf[0] == 0x80 or inbuf[0] == 0x90:
                self.handleNotes(inbuf)
                continue
