import { useCallback, useEffect, useRef, useState } from 'react'
import {
  ApiRequestError,
  submitMeetingVoice,
  type MeetingVoiceResponse,
} from '../api/meeting'

export type SubmitStatus = 'idle' | 'submitting' | 'success' | 'error'

interface UseMeetingSubmitResult {
  submitStatus: SubmitStatus
  result: MeetingVoiceResponse | null
  error: string | null
  submit: (audioBlob: Blob) => Promise<void>
  reset: () => void
}

function buildAudioSource(response: MeetingVoiceResponse): string | null {
  if (response.audio_url) {
    return response.audio_url
  }
  if (response.audio_base64) {
    const mime = response.audio_mime_type ?? 'audio/mpeg'
    return `data:${mime};base64,${response.audio_base64}`
  }
  return null
}

export function useMeetingSubmit(): UseMeetingSubmitResult {
  const [submitStatus, setSubmitStatus] = useState<SubmitStatus>('idle')
  const [result, setResult] = useState<MeetingVoiceResponse | null>(null)
  const [error, setError] = useState<string | null>(null)
  const abortRef = useRef<AbortController | null>(null)

  const reset = useCallback(() => {
    abortRef.current?.abort()
    abortRef.current = null
    setSubmitStatus('idle')
    setResult(null)
    setError(null)
  }, [])

  const submit = useCallback(async (audioBlob: Blob) => {
    abortRef.current?.abort()
    const controller = new AbortController()
    abortRef.current = controller

    setSubmitStatus('submitting')
    setError(null)
    setResult(null)

    try {
      const response = await submitMeetingVoice(audioBlob, controller.signal)
      setResult(response)
      setSubmitStatus('success')
    } catch (err) {
      if (err instanceof DOMException && err.name === 'AbortError') {
        return
      }
      const message =
        err instanceof ApiRequestError
          ? err.message
          : err instanceof Error
            ? err.message
            : '提交失败，请稍后重试'
      setError(message)
      setSubmitStatus('error')
    }
  }, [])

  useEffect(() => {
    return () => abortRef.current?.abort()
  }, [])

  return { submitStatus, result, error, submit, reset }
}

export { buildAudioSource }
