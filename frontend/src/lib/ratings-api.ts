import { apiRequest } from "./task-api";

type Participant = { user_id: string; full_name: string };
type Rating = { rating_id: string; score: number; comment: string; created_at: string };

export type Review = Rating & {
  task_id: string;
  task_title: string;
  reviewer_role: "EMPLOYER" | "EXECUTOR";
  reviewer: Participant;
  reviewee: Participant;
};

export type Eligibility = {
  task_id: string;
  can_rate: boolean;
  reason: "ALREADY_RATED" | "NO_ACCEPTED_EXECUTOR" | "TASK_NOT_COMPLETED" | null;
  target_user: Participant | null;
  existing_rating: Rating | null;
};

const taskPath = (id: string) => "/api/tasks/" + encodeURIComponent(id);

export function getReviews(userId: string, page: number, signal?: AbortSignal) {
  return apiRequest<{ next: string | null; results: Review[]; average_rating: number; rating_count: number }>(
    `/api/users/${encodeURIComponent(userId)}/reviews/?page=${page}&page_size=25`,
    { signal },
  );
}

export function getEligibility(id: string, signal: AbortSignal) {
  return apiRequest<Eligibility>(taskPath(id) + "/rating-eligibility/", { signal });
}

export function submitRating(id: string, score: number, comment: string) {
  return apiRequest<Review>(taskPath(id) + "/ratings/", {
    method: "POST",
    body: JSON.stringify({ score, comment: comment.trim() }),
  });
}
