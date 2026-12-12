import type { CategoryInfo, ServiceRequest } from '../requests/requestApi'

// Shared test data for the staff desk tests.
export const CATEGORIES: CategoryInfo[] = [
  {
    category: 'kayip_esya',
    department: 'Kayıp Eşya Bürosu',
    default_urgency: 'medium',
    notes: ['Kimlik kaybı için Nüfus Müdürlüğü yönlendirmesi yapılır.'],
    mandatory_fields: ['kaybolma yeri', 'kaybolma zamanı'],
  },
  {
    category: 'su_tesisat',
    department: 'İSKİ',
    default_urgency: 'medium',
    notes: ['Planlı kesinti olup olmadığı kontrol edilir.'],
    mandatory_fields: ['ilçe/mahalle'],
  },
]

export const WAITING: ServiceRequest = {
  id: `req_${'c'.repeat(32)}`,
  created_at: '2026-12-12T10:00:00+00:00',
  status: 'CITIZEN_CONFIRMED',
  source_glosses: ['CUZDAN', 'KIMLIK', 'YOK', 'DUN'],
  turkish_summary: 'Dün cüzdan ve kimlik kayboldu.',
  intent: 'lost_item',
  category: 'kayip_esya',
  department: 'Kayıp Eşya Bürosu',
  urgency: 'medium',
  location: null,
  duration: 'since_yesterday',
  rag_references: [
    {
      parent_id: 'lost_item_wallet_id_01',
      title: 'Kayıp Cüzdan ve Kimlik Bildirimi',
      department: 'Kayıp Eşya Bürosu',
      category: 'kayip_esya',
      sla: '3 iş günü',
      text: 'Vatandaşa eşyanın kaybolduğu yer ve zaman sorulur.',
      score: 0.42,
    },
  ],
  citizen_confirmed: true,
  staff_approved: false,
  staff_edited: false,
}
