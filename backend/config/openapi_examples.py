"""Illustrative response bodies used only by the OpenAPI generator."""

from .sprint4_schema import EMPLOYER, EXECUTOR, NOW, PROFILE, RESERVATION, TASK, uid


CATEGORY, BID, WALLET = uid(40), uid(41), uid(42)
START, END = "2026-12-12T09:00:00Z", "2026-12-12T10:00:00Z"
TITLE = "Deliver a parcel"
DESCRIPTION = "Collect the parcel and deliver it to the recipient."
CRITERIA = "Obtain the recipient's signature."
PHONE = "09120000001"
PAGE = dict(count=0, previous=None, next=None, results=[])
USER = dict(user_id=EXECUTOR, full_name="Sara Ahmadi", phone=PHONE)
AVATAR = dict(avatar_key="preset:avatar_1", avatar_type="preset", avatar_id="avatar_1", avatar_url=None)
METRICS = dict(completed_tasks_count=0, active_tasks_count=1, average_rating=0.0, rating_count=0)
AREA = dict(service_area_city="Tehran", service_area_region="Central",
            service_area_latitude=None, service_area_longitude=None, service_area_radius_km=None)
CATEGORY_INFO = dict(category_id=CATEGORY, name="Delivery", description="Local delivery services.", parent_category_id=None)
TASK_INFO = dict(task_id=TASK, category_id=CATEGORY, category_name="Delivery", title=TITLE,
                 description=DESCRIPTION, estimated_duration_minutes=60, wage_budget_amount=1000000,
                 currency_code="IRR", item_cost_cap_amount=0, receipt_required=False,
                 execution_window_start_at=START, execution_window_end_at=END, deadline_at=END,
                 proposal_deadline_at="2026-12-11T18:00:00Z", delivery_criteria=CRITERIA, created_at=NOW)
DISCOVERY = dict(TASK_INFO, status="OPEN", published_at=NOW, locations=[], required_skills=[])
DRAFT = dict(TASK_INFO, status="DRAFT", employer_user_id=EMPLOYER, urgency="NORMAL",
             published_at=None, saved_locations=[], updated_at=NOW)
CONSISTENCY = dict(status="unavailable", ai_available=False, needs_review=False, is_advisory=True,
                   message="بررسی هوشمند در حال حاضر در دسترس نیست. می‌توانید ثبت کار را ادامه دهید.",
                   title_description_consistent=None, duration_is_reasonable=None,
                   suggested_duration_minutes=None, reason=None)
BID_TERMS = dict(bid_id=BID, status="ACTIVE", proposed_wage_amount=1000000, proposed_duration_minutes=60,
                 message="I can deliver this parcel on time.", expires_at="2026-12-11T18:00:00Z")
BID_INFO = dict(BID_TERMS, task_id=TASK, task_title=TITLE, task_currency_code="IRR",
                executor_profile_id=PROFILE, created_at=NOW)
RESERVED = dict(labor_amount=1000000, expense_amount=0, reserved_amount=1100000, currency_code="IRR",
                platform_fee_rate_bps=500, platform_fee_amount=50000, employer_fee_rate_bps=1000,
                employer_fee_amount=100000, net_worker_labor_amount=950000, total_platform_fee_amount=150000,
                fee_payer="SPLIT", fee_included_in_reserved_amount=True)
AFTER_HOLD = dict(available_balance_after_reservation=900000, reserved_balance_after_reservation=1100000)
IDENTITY = dict(first_name="Sara", last_name="Ahmadi", national_code="1234567891", birth_date="2000-01-15",
                iban="IR820540102680020817909002", mobile=PHONE, updated_at=NOW)
FRONT = dict(document_id=uid(43), document_type="NATIONAL_CARD_FRONT", original_file_name="front.jpg",
             mime_type="image/jpeg", size_bytes=2048, uploaded_at=NOW)
BACK = dict(FRONT, document_id=uid(44), document_type="NATIONAL_CARD_BACK", original_file_name="back.jpg")
APPLICATION = dict(verification_status="PENDING", application_submitted_at=NOW,
                   reviewed_at=None, approved_at=None, rejection_reason=None, documents=[FRONT, BACK])
ADMIN_DETAIL = dict(APPLICATION, **AREA, executor_profile_id=PROFILE, applicant=dict(USER, email="sara@example.com"),
                    bio="Local courier.", work_interests=["Delivery"], reviewed_by_user=None, identity=IDENTITY)
SLOT = dict(availability_id=uid(45), weekday=0, start_time="09:00:00", end_time="17:00:00",
            created_at=NOW, updated_at=NOW)
RATING_USER = dict(user_id=EXECUTOR, full_name="Sara Ahmadi", avatar_type=None, avatar_id=None, avatar_url=None)
AVATAR_FILE = f"avatars/{EXECUTOR}/00000000000000000000000000000001.jpg"
UPLOAD = dict(avatar_key=AVATAR_FILE, avatar_type="upload", avatar_id=None,
              avatar_url=f"https://example.com/media/{AVATAR_FILE}")

RESPONSES = {
    "AdminWorkerVerificationDetail": ADMIN_DETAIL,
    "CaptchaChallengeResponse": dict(provider="google_recaptcha_v2", action="register", challenge=uid(46),
                                    site_key="example-site-key", fallback_available=True),
    "CaptchaVerifyResponse": dict(provider="google_recaptcha_v2", token="example-single-use-proof", expires_in=300),
    "AuthResponse": dict(user=USER, access="example-access-token", refresh="example-refresh-token"),
    "TokenRefreshResponse": dict(access="example-access-token"),
    "OTPPendingResponse": dict(detail="Verification code requested.", requires_verification=True),
    "OTPMessageResponse": dict(detail="If this number has an eligible account, a verification code has been requested."),
    "TaskCategory": dict(CATEGORY_INFO, parent_category_name=None),
    "CategoryWrite": dict(CATEGORY_INFO, is_active=True),
    "TaskDiscovery": DISCOVERY,
    "SavedTask": dict(task_id=TASK, saved_at=NOW, task=DISCOVERY),
    "TaskRead": dict(DRAFT, required_skills=[]),
    "TaskCreateResponse": dict(DRAFT, ai_consistency=CONSISTENCY),
    "TaskConsistencyOutcome": CONSISTENCY,
    "TaskActionResponse": dict(task_id=TASK, status="CANCELLED", updated_at=NOW),
    "LandingStats": dict(specialists_count=4, published_tasks_count=7, collaborations_count=2,
                         satisfaction_percent=None, period="ALL_TIME"),
    "LandingRecommendationOutput": dict(category=dict(CATEGORY_INFO, parent_category_name=None), tasks=[],
                                        mode_supported=True, reason="NO_MATCHING_TASKS"),
    "RecommendationResponse": dict(status="disabled", data_source="disabled", is_demo=False,
                                   ranker_version="m8-hybrid-multi-interest", ranking_method="baseline",
                                   ai_available=False, as_of=NOW, eligible_count=0, recommendations=[]),
    "PriceSuggestionResponse": dict(status="disabled", data_source=None, sample_count=0, historical_sample_count=0,
                                    ai_min_amount=None, ai_max_amount=None, baseline_min_amount=None,
                                    baseline_max_amount=None, difficulty_level=None, ai_available=False,
                                    estimation_method=None, model_version=None, dataset_version=None,
                                    reason="پیشنهاد قیمت غیرفعال است؛ دستمزد را دستی تعیین کنید.", currency_code="IRR", is_advisory=True,
                                    price_estimate_id=None, persistence_status="not_applicable"),
    "NotificationListResponse": dict(PAGE, unread_count=0),
    "NotificationMarkReadResponse": dict(notification_id=uid(47), is_read=True, read_at=NOW, unread_count=0),
    "NotificationMarkAllReadResponse": dict(updated_count=3, unread_count=0),
    "NotificationUnreadCount": dict(unread_count=3),
    "BidRead": dict(BID_INFO, employer_name="Ali Karimi", task_wage_budget_amount=1000000, updated_at=NOW),
    "EmployerBidDetail": dict(BID_INFO, executor_name=USER["full_name"], executor_bio="Local courier.",
                              executor_verification_status="APPROVED", task_description=DESCRIPTION, task_status="OPEN",
                              task_wage_budget_amount=1000000, task_estimated_duration_minutes=60,
                              task_execution_window_start_at=START, task_execution_window_end_at=END,
                              task_proposal_deadline_at=TASK_INFO["proposal_deadline_at"],
                              task_delivery_criteria=CRITERIA, updated_at=NOW),
    "BidDecisionResponse": dict(bid_id=BID, task_id=TASK, status="REJECTED", task_status="OPEN", updated_at=NOW),
    "BidAssignmentResponse": dict(RESERVED, **AFTER_HOLD, bid_id=BID, task_id=TASK, status="ACCEPTED",
                                  task_status="ASSIGNED", updated_at=NOW, escrow_reservation_id=RESERVATION,
                                  escrow_public_reference="ESC-000001", escrow_status="HELD", task_title=TITLE,
                                  executor_name=USER["full_name"], wallet_total_balance=2000000),
    "BidAssignmentPreview": dict(
        task=dict(task_id=TASK, title=TITLE, description=DESCRIPTION, category_name="Delivery", status="OPEN",
                  currency_code="IRR", receipt_required=False, execution_window_start_at=START,
                  execution_window_end_at=END, deadline_at=END, delivery_criteria=CRITERIA, locations=[]),
        bid=BID_TERMS, executor=dict(RATING_USER, **METRICS, profile_id=PROFILE, verification_status="APPROVED",
                                     bio="Local courier."), reservation_preview=RESERVED,
        wallet=dict(AFTER_HOLD, wallet_id=WALLET, currency_code="IRR", total_balance=2000000,
                    available_balance=2000000, reserved_balance=0, required_reservation_amount=1100000,
                    shortfall_amount=0, has_sufficient_balance=True, currency_matches=True),
        can_confirm=True, blocking_reason=None),
    "EmployerAssignedExecutor": dict(RATING_USER, **METRICS, task_id=TASK, task_status="ASSIGNED", accepted_bid_id=BID,
                                     executor_profile_id=PROFILE, bio="Local courier.", verification_status="APPROVED",
                                     service_area_city="Tehran", service_area_region="Central", can_view_phone=False, phone=None),
    "ExecutorTaskDetail": dict(task_id=TASK, title=TITLE, description=DESCRIPTION, category_id=CATEGORY,
                               category_name="Delivery", status="ASSIGNED", accepted_bid_id=BID, agreed_wage_amount=1000000,
                               currency_code="IRR", proposed_duration_minutes=60, assigned_at=NOW, started_at=None,
                               execution_window_start_at=START, execution_window_end_at=END, due_at=END,
                               remaining_seconds=None, server_time=START, progress_percent=0, reports_count=0,
                               escrow_verified=True, secured_amount=1100000, net_worker_amount=950000,
                               platform_fee_amount=50000, can_start=True, can_report_progress=False, can_submit_delivery=False,
                               can_view_private_details=False, employer=dict(user_id=EMPLOYER, full_name="Ali Karimi",
                                   avatar_type=None, avatar_id=None, avatar_url=None, completed_tasks_count=0,
                                   average_rating=0.0, rating_count=0), delivery_criteria=CRITERIA, item_cost_cap_amount=0,
                               receipt_required=False, required_skills=[], locations=[], version=2),
    "TaskPrivateDetails": dict(task_id=TASK, employer_user_id=EMPLOYER, employer_name="Ali Karimi",
                               employer_phone="09120000002", locations=[]),
    "MyProfile": dict(USER, **AVATAR, **METRICS, email="sara@example.com", birth_date=None, province_id=None,
                      city_id=None, bio="Local courier.", verification_status="APPROVED", created_at=NOW, updated_at=NOW),
    "PublicWorkerProfile": dict(AVATAR, **METRICS, profile_id=PROFILE, user_id=EXECUTOR, full_name=USER["full_name"],
                                bio="Local courier.", skills=[], province="Tehran", city="Tehran", verification_status="APPROVED"),
    "ProfileAvatarRead": AVATAR,
    "WorkerAvailabilityRead": SLOT,
    "WorkerAvailabilityCollection": dict(availability_timezone="Asia/Tehran", slots=[SLOT]),
    "WorkerPreferencesRead": dict(work_interests=["Delivery"], preferred_categories=[]),
    "WorkerServiceArea": dict(AREA, covers_entire_city=True),
    "WorkerServiceNeighborhoodRead": dict(neighborhood_id=uid(48), name="Central"),
    "WorkerSkillRead": dict(worker_skill_id=uid(49), skill=dict(skill_id=uid(50), name="Parcel handling",
                            description="Safe handling of parcels.", category=dict(category_id=CATEGORY, name="Delivery")),
                            proficiency_level="INTERMEDIATE", experience_years=2, created_at=NOW, updated_at=NOW),
    "WorkerStatistics": dict(average_rating=0.0, rating_count=0, completed_tasks_count=0, received_offers_count=0,
                             submitted_bids_count=1, profile_completion_percent=80),
    "WorkerVerificationDocumentRead": FRONT,
    "WorkerVerificationIdentityRead": IDENTITY,
    "WorkerVerificationStatus": dict(APPLICATION, identity_saved=True, national_code_masked="******7891",
                                     iban_masked="IR" + "*" * 20 + "9002"),
    "RatingEligibility": dict(task_id=TASK, task_status="IN_PROGRESS", can_rate=False, reason="TASK_NOT_COMPLETED",
                              reviewer_role="EMPLOYER", target_user=RATING_USER, existing_rating=None),
    "RatingRead": dict(rating_id=uid(51), task_id=TASK, task_title=TITLE, reviewer_role="EMPLOYER", score=5,
                       comment="Delivered on time.", reviewer=dict(RATING_USER, user_id=EMPLOYER, full_name="Ali Karimi"),
                       reviewee=RATING_USER, created_at=NOW),
    "RatingListResponse": dict(PAGE, average_rating=0.0, rating_count=0),
    "WalletSummary": dict(wallet_id=WALLET, currency_code="IRR", total_balance=2000000, available_balance=2000000,
                          reserved_balance=0, reserved_labor_amount=0, reserved_disputed_amount=0, reserved_expense_amount=0,
                          reserved_employer_fee_amount=0, reserved_task_budget=0, reserved_unclassified_amount=0,
                          balance_excluding_reserved_employer_fee=2000000, updated_at=NOW),
    "WalletTransaction": dict(transaction_id=uid(52), type="DEPOSIT", direction="CREDIT", amount=2000000,
                              currency_code="IRR", status="SUCCEEDED", title="Wallet deposit",
                              description="Wallet deposit", task_id=None, created_at=NOW),
    "WalletDepositResponse": dict(deposit_id=uid(53), status="PENDING", amount=2000000, currency_code="IRR",
                                  payment_url="https://example.com/pay/example", expires_at="2026-12-10T12:15:00Z"),
}

# These actions share serializers but return different states on success.
ACTION_RESPONSES = {
    ("post", "/api/admin/worker-verifications/{executor_profile_id}/approve/"):
        dict(ADMIN_DETAIL, verification_status="APPROVED", approved_at=NOW, reviewed_at=NOW, reviewed_by_user=uid(54)),
    ("post", "/api/admin/worker-verifications/{executor_profile_id}/reject/"):
        dict(ADMIN_DETAIL, verification_status="REJECTED", rejection_reason="Document is unreadable.",
             reviewed_at=NOW, reviewed_by_user=uid(54)),
    ("post", "/api/auth/otp/resend/"): dict(detail="If eligible, a verification code has been requested."),
    ("post", "/api/profile/me/avatar/"): UPLOAD,
    ("post", "/api/tasks/{task_id}/publish/"): dict(RESPONSES["TaskRead"], status="OPEN", published_at=NOW,
                                                    ai_consistency=CONSISTENCY),
    ("delete", "/api/offers/bids/{bid_id}/"): dict(RESPONSES["BidRead"], status="WITHDRAWN"),
}

# Self-contained sample downloads: one-pixel images and a one-page blank PDF.
BINARY_SAMPLES = {
    "image/jpeg": (
        "/9j/4AAQSkZJRgABAQAAAQABAAD/2wBDAAgGBgcGBQgHBwcJCQgKDBQNDAsLDBkSEw8UHRofHh0aHBwgJC4nICIs"
        "IxwcKDcpLDAxNDQ0Hyc5PTgyPC4zNDL/2wBDAQkJCQwLDBgNDRgyIRwhMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIy"
        "MjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjL/wAARCAABAAEDASIAAhEBAxEB/8QAFQABAQAAAAAAAAAAAAAAAAAA"
        "AAf/xAAUEAEAAAAAAAAAAAAAAAAAAAAA/8QAFAEBAAAAAAAAAAAAAAAAAAAAAP/EABQRAQAAAAAAAAAAAAAAAAAA"
        "AAD/2gAMAwEAAhEDEQA/AL+AD//Z"
    ),
    "image/png": (
        "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAIAAACQd1PeAAAADElEQVR42mP4//8/AAX+Av4zEpUUAAAAAElFTkSu"
        "QmCC"
    ),
    "image/webp": (
        "UklGRiQAAABXRUJQVlA4IBgAAAAwAQCdASoBAAEAAUAmJaQAA3AA/vz0AAA="
    ),
    "application/pdf": (
        "JVBERi0xLjQKMSAwIG9iago8PCAvVHlwZSAvQ2F0YWxvZyAvUGFnZXMgMiAwIFIgPj4KZW5kb2JqCjIgMCBvYmoK"
        "PDwgL1R5cGUgL1BhZ2VzIC9Db3VudCAxIC9LaWRzIFszIDAgUl0gPj4KZW5kb2JqCjMgMCBvYmoKPDwgL1R5cGUg"
        "L1BhZ2UgL1BhcmVudCAyIDAgUiAvTWVkaWFCb3ggWzAgMCAxMCAxMF0gL1Jlc291cmNlcyA8PCA+PiA+PgplbmRv"
        "YmoKeHJlZgowIDQKMDAwMDAwMDAwMCA2NTUzNSBmIAowMDAwMDAwMDA5IDAwMDAwIG4gCjAwMDAwMDAwNTggMDAw"
        "MDAgbiAKMDAwMDAwMDExNSAwMDAwMCBuIAp0cmFpbGVyCjw8IC9TaXplIDQgL1Jvb3QgMSAwIFIgPj4Kc3RhcnR4"
        "cmVmCjIwMQolJUVPRgo="
    ),
}
