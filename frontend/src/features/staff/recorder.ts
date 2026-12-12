/**
 * Staff microphone capture with the browser MediaRecorder (webm/opus, D13). Audio stays in
 * memory until it is posted once for transcription; the microphone is released on stop.
 */
export interface Recording {
  stop: () => Promise<Blob>
}

export type StartRecording = () => Promise<Recording>

const PREFERRED_TYPES = ['audio/webm;codecs=opus', 'audio/webm', 'audio/ogg;codecs=opus']

function supportedType(): string | undefined {
  return PREFERRED_TYPES.find((type) => MediaRecorder.isTypeSupported(type))
}

export const startMicRecording: StartRecording = async () => {
  const stream = await navigator.mediaDevices.getUserMedia({ audio: true })
  const mimeType = supportedType()
  const recorder = new MediaRecorder(stream, mimeType ? { mimeType } : undefined)
  let chunks: Blob[] = []
  recorder.ondataavailable = (event) => {
    if (event.data.size > 0) {
      chunks = [...chunks, event.data]
    }
  }
  recorder.start()

  return {
    stop: () =>
      new Promise<Blob>((resolve) => {
        recorder.onstop = () => {
          stream.getTracks().forEach((track) => track.stop())
          resolve(new Blob(chunks, { type: recorder.mimeType || 'audio/webm' }))
        }
        recorder.stop()
      }),
  }
}
