import { useState } from 'react';

export function QuestionInput({ onSubmit, loading }) {
  const [question, setQuestion] = useState('');
  const [task, setTask] = useState(3);

  const handleSubmit = (e) => {
    e.preventDefault();
    if (!question.trim()) return;
    onSubmit(question, task);
    setQuestion('');
  };

  return (
    <form onSubmit={handleSubmit} className="p-4 bg-white border-b">
      <div className="max-w-4xl mx-auto">
        <div className="flex gap-2 mb-2">
          <button
            type="button"
            onClick={() => setTask(2)}
            className={`px-3 py-1 text-sm rounded ${
              task === 2
                ? 'bg-blue-600 text-white'
                : 'bg-gray-200 text-gray-700 hover:bg-gray-300'
            }`}
          >
            任务二
          </button>
          <button
            type="button"
            onClick={() => setTask(3)}
            className={`px-3 py-1 text-sm rounded ${
              task === 3
                ? 'bg-blue-600 text-white'
                : 'bg-gray-200 text-gray-700 hover:bg-gray-300'
            }`}
          >
            任务三
          </button>
        </div>
        <div className="flex gap-2">
          <input
            type="text"
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            placeholder="请输入您的问题..."
            className="flex-1 px-4 py-2 border rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500"
            disabled={loading}
          />
          <button
            type="submit"
            disabled={loading || !question.trim()}
            className="px-6 py-2 bg-blue-600 text-white rounded-lg hover:bg-blue-700 disabled:opacity-50 disabled:cursor-not-allowed"
          >
            {loading ? '处理中...' : '提问'}
          </button>
        </div>
      </div>
    </form>
  );
}
