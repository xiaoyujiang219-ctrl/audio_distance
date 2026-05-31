export interface MeetingVoiceResponse {
  /** ASR 识别出的原始文本 */
  transcript?: string
  /** DeepSeek 生成的最终回复文本 */
  reply_text?: string
  /** 后端返回的 TTS 音频（base64 或 URL，二选一） */
  audio_base64?: string
  audio_url?: string
  /** 音频 MIME 类型，默认 audio/mpeg */
  audio_mime_type?: string
}

export interface ApiErrorBody {
  detail?: string
  message?: string
}

export class ApiRequestError extends Error {
  status: number

  constructor(message: string, status: number) {
    super(message)
    this.name = 'ApiRequestError'
    this.status = status
  }
}

const API_BASE = '/api'

async function parseError(response: Response): Promise<string> {
  try {
    const body = (await response.json()) as ApiErrorBody
    return body.detail ?? body.message ?? response.statusText
  } catch {
    return response.statusText || '请求失败'
  }
}

/**
 * 上传录音并获取相遇地点推荐结果。
 * 后端接口约定：POST /api/meeting/voice，multipart 字段名 audio
 */
export async function submitMeetingVoice(
  audioBlob: Blob,
  signal?: AbortSignal,
): Promise<MeetingVoiceResponse> {
  const formData = new FormData()
  formData.append('audio', audioBlob, 'recording.webm')

  const response = await fetch(`${API_BASE}/meeting/voice`, {
    method: 'POST',
    body: formData,
    signal,
  })

  if (!response.ok) {
    const message = await parseError(response)
    throw new ApiRequestError(message, response.status)
  }

  return (await response.json()) as MeetingVoiceResponse
}
