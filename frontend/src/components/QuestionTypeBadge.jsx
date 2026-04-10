import { cn } from '../utils/cn';

export function QuestionTypeBadge({ type }) {
  const typeConfig = {
    structured: { label: '结构化查询', color: 'bg-blue-100 text-blue-800' },
    multi_intent: { label: '多意图查询', color: 'bg-purple-100 text-purple-800' },
    research_lookup: { label: '研报检索', color: 'bg-green-100 text-green-800' },
    attribution: { label: '归因分析', color: 'bg-orange-100 text-orange-800' },
    attribution_enhanced: { label: '归因分析(增强)', color: 'bg-orange-100 text-orange-800' },
    unknown: { label: '未知类型', color: 'bg-gray-100 text-gray-800' }
  };

  const config = typeConfig[type] || typeConfig.unknown;

  return (
    <span className={cn('px-2 py-1 text-xs font-medium rounded-full', config.color)}>
      {config.label}
    </span>
  );
}
