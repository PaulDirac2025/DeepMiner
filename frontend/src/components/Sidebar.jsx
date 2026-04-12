import { cn } from '../utils/cn';

export function Sidebar({ conversations, selectedId, onSelect, onRefresh, onNewChat }) {
  return (
    <div className="w-80 bg-gray-50 border-r border-gray-200 flex flex-col">
      <div className="p-4 border-b border-gray-200 bg-white">
        <div className="flex items-center justify-between">
          <h1 className="text-lg font-bold text-gray-900 flex items-center gap-2">
            📊 DeepMiner
          </h1>
          <div className="flex gap-1">
            {onNewChat && (
              <button
                onClick={onNewChat}
                className="p-2 text-gray-500 hover:text-blue-600 hover:bg-blue-50 rounded-lg transition-colors"
                title="新建对话"
              >
                <svg xmlns="http://www.w3.org/2000/svg" className="h-5 w-5" viewBox="0 0 20 20" fill="currentColor">
                  <path fillRule="evenodd" d="M10 3a1 1 0 011 1v5h5a1 1 0 110 2h-5v5a1 1 0 11-2 0v-5H4a1 1 0 110-2h5V4a1 1 0 011-1z" clipRule="evenodd" />
                </svg>
              </button>
            )}
            {onRefresh && (
              <button
                onClick={onRefresh}
                className="p-2 text-gray-500 hover:text-blue-600 hover:bg-blue-50 rounded-lg transition-colors"
                title="刷新列表"
              >
                <svg xmlns="http://www.w3.org/2000/svg" className="h-5 w-5" viewBox="0 0 20 20" fill="currentColor">
                  <path fillRule="evenodd" d="M4 2a1 1 0 011 1v2.101a7.002 7.002 0 0111.601 2.566 1 1 0 11-1.885.666A5.002 5.002 0 005.999 7H9a1 1 0 010 2H4a1 1 0 01-1-1V3a1 1 0 011-1zm.008 9.057a1 1 0 011.276.61A5.002 5.002 0 0014.001 13H11a1 1 0 110-2h5a1 1 0 011 1v5a1 1 0 11-2 0v-2.101a7.002 7.002 0 01-11.601-2.566 1 1 0 01.61-1.276z" clipRule="evenodd" />
                </svg>
              </button>
            )}
          </div>
        </div>
      </div>
      
      <div className="flex-1 overflow-y-auto p-3">
        <h2 className="text-xs font-semibold text-gray-500 uppercase tracking-wider mb-3 px-2">
          问题列表 ({conversations.length})
        </h2>
        
        {conversations.length === 0 ? (
          <div className="text-center text-gray-400 py-8">
            <p>暂无问题记录</p>
            <p className="text-sm mt-2">请在上方输入问题开始提问</p>
          </div>
        ) : (
          <div className="space-y-2">
            {conversations.map((conv) => {
              const firstQuestion = conv.turns?.[0]?.question || '';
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
                      {conv.turns?.length || 0} 轮
                    </span>
                  </div>
                  <p className="text-xs opacity-90 line-clamp-2">
                    {truncatedQuestion}
                  </p>
                </button>
              );
            })}
          </div>
        )}
      </div>
    </div>
  );
}
