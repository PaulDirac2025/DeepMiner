import { cn } from '../utils/cn';
import { Message } from './Message';
import { SQLPanel } from './SQLPanel';
import { QuestionTypeBadge } from './QuestionTypeBadge';

export function ChatArea({ conversation }) {
  if (!conversation) {
    return (
      <div className="flex-1 flex items-center justify-center text-gray-400">
        <p>请从左侧选择一个问题</p>
      </div>
    );
  }

  return (
    <div className="flex-1 overflow-y-auto p-6">
      <div className="max-w-4xl mx-auto">
        <div className="mb-6 pb-4 border-b border-gray-200">
          <h2 className="text-xl font-bold text-gray-900 mb-2">
            {conversation.question_id}
          </h2>
          <QuestionTypeBadge type={conversation.question_type} />
        </div>

        {conversation.turns.map((turn) => (
          <div key={turn.turn_index} className="mb-8">
            <Message
              role="user"
              content={turn.question}
            />
            <Message
              role="assistant"
              content={turn.answer.content}
              image={turn.answer.image}
              references={turn.answer.references}
            />
          </div>
        ))}

        <SQLPanel sql={conversation.sql} />
      </div>
    </div>
  );
}
