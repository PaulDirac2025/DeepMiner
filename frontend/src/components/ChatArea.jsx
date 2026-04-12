import { Message } from './Message';
import { SQLPanel } from './SQLPanel';
import { QuestionTypeBadge } from './QuestionTypeBadge';

export function ChatArea({ conversation, apiBase, loading }) {
  if (!conversation) {
    return (
      <div className="flex-1 flex items-center justify-center text-gray-400">
        <div className="text-center">
          <p className="text-lg mb-2">👋 欢迎使用 DeepMiner</p>
          <p className="text-sm">请从左侧选择一个问题，或在上方输入新问题开始对话</p>
        </div>
      </div>
    );
  }

  const processImagePath = (image) => {
    if (!image) return null;
    if (typeof image === 'string') {
      if (image.startsWith('http')) return image;
      if (image.startsWith('./result/')) {
        return `${apiBase}/api/images/${image.replace('./result/', '')}`;
      }
      return `${apiBase}/api/images/${image}`;
    }
    if (Array.isArray(image)) {
      return image.map(img => processImagePath(img));
    }
    return image;
  };

  return (
    <div className="flex-1 overflow-y-auto p-6">
      {loading && (
        <div className="fixed inset-0 bg-black/10 flex items-center justify-center z-50">
          <div className="bg-white rounded-lg shadow-lg p-6 flex items-center gap-3">
            <div className="animate-spin rounded-full h-6 w-6 border-b-2 border-blue-600"></div>
            <span className="text-gray-700">正在处理...</span>
          </div>
        </div>
      )}
      
      <div className="max-w-4xl mx-auto">
        <div className="mb-6 pb-4 border-b border-gray-200">
          <h2 className="text-xl font-bold text-gray-900 mb-2">
            {conversation.question_id}
          </h2>
          <QuestionTypeBadge type={conversation.question_type} />
        </div>

        {conversation.turns?.map((turn) => (
          <div key={turn.turn_index} className="mb-8">
            <Message
              role="user"
              content={turn.question}
            />
            <Message
              role="assistant"
              content={turn.answer?.content || ''}
              image={processImagePath(turn.answer?.image)}
              references={turn.answer?.references || []}
            />
          </div>
        ))}

        <SQLPanel sql={conversation.sql} />
      </div>
    </div>
  );
}
