import { cn } from '../utils/cn';

export function Sidebar({ conversations, selectedId, onSelect }) {
  return (
    <div className="w-80 bg-gray-50 border-r border-gray-200 flex flex-col">
      <div className="p-4 border-b border-gray-200 bg-white">
        <h1 className="text-lg font-bold text-gray-900 flex items-center gap-2">
          📊 上市公司财报智能问数助手
        </h1>
      </div>
      
      <div className="flex-1 overflow-y-auto p-3">
        <h2 className="text-xs font-semibold text-gray-500 uppercase tracking-wider mb-3 px-2">
          问题列表
        </h2>
        
        <div className="space-y-2">
          {conversations.map((conv) => {
            const firstQuestion = conv.turns[0]?.question || '';
            const truncatedQuestion = 
              firstQuestion.length > 50 
                ? firstQuestion.substring(0, 50) + '...' 
                : firstQuestion;

            return (
              <button
                key={conv.question_id}
                onClick={() => onSelect(conv.question_id)}
                className={cn(
                  'w-full text-left px-4 py-3 rounded-lg transition-all',
                  selectedId === conv.question_id
                    ? 'bg-blue-600 text-white shadow-md'
                    : 'bg-white text-gray-700 hover:bg-gray-100 border border-gray-200'
                )}
              >
                <div className="flex items-center justify-between mb-1">
                  <span className="font-semibold text-sm">
                    {conv.question_id}
                  </span>
                  <span className="text-xs opacity-75">
                    {conv.turns.length} 轮
                  </span>
                </div>
                <p className="text-xs opacity-90 line-clamp-2">
                  {truncatedQuestion}
                </p>
              </button>
            );
          })}
        </div>
      </div>
    </div>
  );
}
