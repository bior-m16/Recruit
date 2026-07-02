import { useState } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import { get, post } from '../api.js';
import { Spinner, useFetch, useToast } from '../components.jsx';
import { PostCard } from './Feed.jsx';

export default function PostDetail() {
  const { id } = useParams();
  const navigate = useNavigate();
  const toast = useToast();
  const [comment, setComment] = useState('');
  const { data: p, loading, reload } = useFetch(() => get(`/api/posts/${id}`), [id]);

  if (loading) return <Spinner />;
  if (!p) return <p className="empty">Post not found.</p>;

  async function submitComment() {
    if (!comment.trim()) return;
    try {
      await post(`/api/posts/${id}/comments`, { content: comment });
      setComment('');
      reload();
    } catch (e) { toast(e.message, 'error'); }
  }

  return (
    <div style={{ maxWidth: 640, margin: '0 auto' }}>
      <button className="btn ghost sm mb-1" onClick={() => navigate(-1)}>← Back</button>
      <PostCard post={p} detail onChanged={() => navigate('/')} />
      <div className="card tight row">
        <input className="input" placeholder="Add a comment…" value={comment}
          onChange={(e) => setComment(e.target.value)}
          onKeyDown={(e) => e.key === 'Enter' && submitComment()}
          aria-label="Add a comment" />
        <button className="btn sm" onClick={submitComment} disabled={!comment.trim()}>Reply</button>
      </div>
    </div>
  );
}
