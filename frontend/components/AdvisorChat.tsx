'use client';

import { useState } from 'react';
import { AiConnect } from '@tensorpass/aiconnect';
import { AiChatPanel, AiConnectProvider } from '@tensorpass/aiconnect-react';
import '@tensorpass/aiconnect-react/styles.css';
import { chatPolicy } from '@/lib/chatPolicy';

function createClient() {
  return new AiConnect({ siteKey: process.env.NEXT_PUBLIC_TENSORPASS_SITE_KEY });
}

export function AdvisorChat() {
  const [client] = useState(createClient);

  return (
    <AiConnectProvider client={client} locale="en">
      <AiChatPanel
        mcp="/api/mcp"
        system={chatPolicy.instructions}
        guards={chatPolicy}
        title="DevStack Advisor"
        suggestions={chatPolicy.sampleQuestions}
        toolLabels={{
          search_stacks: 'Searching stack catalog',
          compare_stacks: 'Comparing architectures',
          estimate_monthly_cost: 'Estimating monthly cost',
          get_migration_checklist: 'Preparing launch checklist',
        }}
        credit
      />
    </AiConnectProvider>
  );
}
