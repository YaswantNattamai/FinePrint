import type { DocType } from '@/lib/types'

export const DOC_TYPE_LABELS: Record<DocType, string> = {
  lease: 'Lease',
  insurance: 'Insurance',
  employment: 'Employment',
  subscription: 'Subscription',
  loan: 'Loan',
  warranty: 'Warranty',
  terms_of_service: 'Terms of service',
  medical: 'Medical',
  other: 'Document',
}

const GENERAL = [
  'What deadlines should I know about?',
  'Are there any fees or penalties?',
  'What could work against me in this document?',
]

const BY_TYPE: Partial<Record<DocType, string[]>> = {
  lease: [
    'When do I get my security deposit back?',
    'Can I end my lease early, and what would it cost?',
    'Am I allowed to have a pet?',
  ],
  insurance: [
    'What is not covered by my policy?',
    'What is my deductible?',
    'How do I make a claim, and are there deadlines?',
  ],
  employment: [
    'How much notice do I have to give if I quit?',
    'Is there a non-compete or non-solicitation clause?',
    'What happens to my bonus or equity if I leave?',
  ],
  subscription: [
    'How do I cancel, and is there a fee?',
    'Does it renew automatically?',
    'Can they raise the price?',
  ],
  loan: [
    'What happens if I miss a payment?',
    'Can I pay it off early without a penalty?',
    'What is the total interest rate?',
  ],
  warranty: ['What does the warranty not cover?', 'How long does it last?', 'How do I make a claim?'],
  terms_of_service: [
    'Can they change the terms without telling me?',
    'Do I have to use arbitration instead of going to court?',
    'What do they do with my data?',
  ],
}

/** Up to four questions, tailored to the kinds of documents the user has uploaded. */
export function suggestedQuestions(types: DocType[]): string[] {
  const picked: string[] = []
  for (const type of new Set(types)) {
    for (const q of BY_TYPE[type] ?? []) if (picked.length < 4 && !picked.includes(q)) picked.push(q)
  }
  for (const q of GENERAL) if (picked.length < 4) picked.push(q)
  return picked
}
