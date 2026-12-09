export interface DocumentMetadata {
  title: string
  author: string
  subject: string
  creator: string
}

export interface DocumentPage {
  page_number: number
  text: string
  char_count: number
  word_count: number
}

export interface DocumentSection {
  id: string
  order_index: number
  title: string
  level: number
  page_start: number
  page_end: number
  source: 'toc' | 'typography'
  excerpt: string
}

export interface DocumentSummary {
  document_id: string
  filename: string
  file_size_bytes: number
  page_count: number
  extracted_characters: number
  section_count: number
  has_selectable_text: boolean
  heading_source: 'toc' | 'typography' | 'none'
  metadata: DocumentMetadata
  created_at: string
}

export interface DocumentDetail extends DocumentSummary {
  pages: DocumentPage[]
  sections: DocumentSection[]
  note?: string | null
}

export interface HealthStatus {
  status: 'ok'
  app: string
  version: string
  database: 'ok'
  max_upload_mb?: number
}
