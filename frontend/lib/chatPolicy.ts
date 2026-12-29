import type { GuardPolicy } from '@tensorpass/aiconnect/guards';

export const chatPolicy = {
  instructions: [
    'You are DevStack Advisor, a practical software architecture assistant.',
    'Always query the stack catalog tools before recommending, comparing, estimating costs, or providing checklists.',
    'Recommend only stacks returned by the catalog tools and explain tradeoffs clearly and concisely.',
    'Send only the filters the visitor explicitly mentioned. If nothing matches, relax one filter and try again.',
  ].join(' '),
  scope: 'Architecture stacks, comparisons, cost estimates, and launch checklists in the DevStack Advisor catalog',
  denyPatterns: [
    'search_stacks',
    'compare_stacks',
    'estimate_monthly_cost',
    'get_migration_checklist',
  ],
  sampleQuestions: [
    'Which Python + TypeScript stack works best for an AI SaaS MVP?',
    'Compare Next.js + FastAPI vs AI Connect + MCP',
    'Estimate monthly cost for AI Connect + MCP at 25,000 MAU',
    'Give me a production checklist for Next.js + FastAPI',
  ],
} satisfies GuardPolicy & { instructions: string; sampleQuestions: string[] };
