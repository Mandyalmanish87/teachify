export interface DocumentMetadata {
  title: string
  author: string
  subject: string
  creator: string
  producer?: string
  creation_date?: string
  mod_date?: string
}

export interface DocumentPage {
  page_number: number
  text: string
  char_count: number
  word_count: number
  has_meaningful_text?: boolean
  needs_ocr?: boolean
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

export type ExtractionStatus = 'pending' | 'processing' | 'completed' | 'failed'

export interface DocumentSummary {
  document_id: string
  filename: string
  file_size_bytes: number
  page_count: number
  extracted_characters: number
  section_count: number
  has_selectable_text: boolean
  heading_source: 'toc' | 'typography' | 'none'
  text_page_count?: number
  empty_page_count?: number
  ocr_needed_page_count?: number
  extraction_status?: ExtractionStatus
  extractor_version?: string
  extracted_at?: string
  extraction_error?: string
  metadata: DocumentMetadata
  created_at: string
}

export interface DocumentDetail extends DocumentSummary {
  pages: DocumentPage[]
  sections: DocumentSection[]
  note?: string | null
}

export interface DocumentExtractionInfo {
  document_id: string
  filename: string
  metadata: DocumentMetadata
  total_pages: number
  text_page_count: number
  empty_page_count: number
  ocr_needed_page_count: number
  extracted_characters: number
  has_selectable_text: boolean
  heading_source: 'toc' | 'typography' | 'none'
  section_count: number
  extraction_status: ExtractionStatus
  extractor_version: string
  extracted_at: string
  extraction_error: string
  needs_reextraction: boolean
  reused_cached: boolean
}

export interface DocumentPagesResponse {
  document_id: string
  total_pages: number
  offset: number
  limit: number
  pages: DocumentPage[]
}

export interface DocumentOutlineResponse {
  document_id: string
  heading_source: 'toc' | 'typography' | 'none'
  total_sections: number
  verified_outline_count: number
  heuristic_heading_count: number
  sections: DocumentSection[]
}

export interface HealthStatus {
  status: 'ok'
  app: string
  version: string
  database: 'ok'
  max_upload_mb?: number
}
