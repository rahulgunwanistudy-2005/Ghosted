// Mirrors services/api/src/ghosted_api/schemas.py and the engine's report model.

export type Door = 'demo_form' | 'sales_inbox' | 'chat_widget' | 'trial_signup' | 'support_inbox';
export type ShopState =
	| 'draft'
	| 'approved'
	| 'knocking'
	| 'watching'
	| 'adjudicating'
	| 'reported'
	| 'closed'
	| 'failed';
export type DoorState =
	| 'pending'
	| 'knocking'
	| 'watching'
	| 'answered'
	| 'ghosted'
	| 'blocked'
	| 'failed'
	| 'not_found';
export type ReplyKind = 'human' | 'auto_reply' | 'bot' | 'marketing' | 'bounce' | 'unknown';
export type Scenario = 'typical' | 'well_run' | 'ghost_town';

export interface DetectedDoor {
	door: Door;
	found: boolean;
	url: string | null;
	detail: string;
	vendor: string | null;
	blocked_reason: string | null;
}

export interface Persona {
	first_name: string;
	last_name: string;
	company: string;
	company_domain: string;
	title: string;
	team_size: string;
	message: string;
	phone: string | null;
}

export interface PlanQuestion {
	key: string;
	text: string;
	topic: string;
}

export interface Plan {
	domain?: string;
	doors?: Door[];
	persona?: Persona;
	questions?: PlanQuestion[];
	windows?: string[];
	detected?: DetectedDoor[];
	friction?: FrictionHint[];
	crawl_gaps?: string[];
	sales_email?: string | null;
	support_email?: string | null;
	demo_url?: string | null;
	chat_url?: string | null;
	signup_url?: string | null;
	watch_hours?: number;
	close_out_note?: boolean;
}

export interface PrepareStatus {
	stage?: 'queued' | 'reading' | 'ready' | 'failed' | string;
	pages?: number;
	claims?: number;
	problems?: string[];
	error?: string;
}

export interface DoorRun {
	id: string;
	door: Door;
	window: string;
	state: DoorState;
	steps: string[];
	blocked_reason: string | null;
	error: string | null;
	knocked_at_sim: string | null;
	first_reply_at_sim: string | null;
	first_reply_kind: ReplyKind | null;
	first_human_reply_at_sim: string | null;
	facts: Record<string, unknown>;
	has_screenshot: boolean;
}

export type ExpectedOutcome = 'human_reply' | 'auto_reply' | 'no_reply' | 'answered' | 'wrong_answer';

export interface Prediction {
	door: Door;
	expected_reply_minutes: number | null;
	expected_outcome: ExpectedOutcome;
}

export interface FunnelFacts {
	monthly_inbound: Partial<Record<Door, number>>;
	win_rate: number;
	win_rate_by_door?: Partial<Record<Door, number>>;
	deal_size: number;
	source?: string;
}

export interface Shop {
	id: string;
	mode: 'lab' | 'real';
	domain: string;
	scenario: Scenario | null;
	state: ShopState;
	prepare_status: PrepareStatus;
	plan: Plan;
	clock_mode: 'compressed' | 'real';
	compression: number;
	anchor_real: string | null;
	anchor_sim: string | null;
	watch_hours: number;
	knocked_at_sim: string | null;
	watch_until_sim: string | null;
	sim_now: string;
	funnel_facts: FunnelFacts;
	failure_reason: string | null;
	plan_approved_by: string | null;
	plan_approved_at: string | null;
	created_at: string;
	doors: DoorRun[];
	predictions: Prediction[];
	claims: Partial<Record<'proposed' | 'confirmed' | 'rejected', number>>;
}

export interface ShopSummary {
	id: string;
	mode: 'lab' | 'real';
	domain: string;
	scenario: Scenario | null;
	state: ShopState;
	created_at: string;
	ghosting_score?: number | null;
}

export interface Claim {
	id: string;
	text: string;
	original_text: string;
	quote: string;
	url: string;
	topic: string;
	status: 'proposed' | 'confirmed' | 'rejected';
	edited: boolean;
}

export interface ShopEvent {
	id: number;
	kind: string;
	door: Door | null;
	at_sim: string;
	at_real: string;
	data: Record<string, unknown>;
}

export interface Message {
	id: string;
	door: Door | null;
	direction: 'in' | 'out';
	transport: string;
	from_addr: string;
	from_name: string | null;
	to_addr: string;
	subject: string;
	body_text: string;
	kind: ReplyKind | 'buyer';
	classification: { kind?: string; method?: string; confidence?: number; reasons?: string[]; founder_reason?: string };
	placement: string;
	auth: Partial<Record<'spf' | 'dkim' | 'dmarc', string>>;
	links: { booking?: string[]; verification?: string[]; unsubscribe?: string | null } & Record<string, unknown>;
	received_at_sim: string;
}

export interface ChatTurn {
	question_key: string;
	question: string;
	answer: string;
	answer_latency_ms: number;
	handoff: boolean;
}

export type ClaimVerdict = 'supported' | 'contradicted' | 'not_covered' | 'honest_unknown' | 'needs_review';

export interface Evidence {
	claim_id?: string;
	quote: string;
	url?: string;
}

export interface Verdict {
	id: string;
	subject_type: 'chat_answer' | 'door' | string;
	subject_key: string;
	question: string | null;
	answer: string | null;
	verdict: string;
	effective_verdict: string;
	evidence: Evidence[];
	rationale: string;
	failure_mode_note: string;
	method: string;
	challenged: boolean;
	challenge_decision: 'override' | 'upheld' | null;
	override_verdict: string | null;
	override_reason: string | null;
	decided_by: string | null;
}

export interface Fix {
	id: string;
	door: Door | null;
	kind: string;
	title: string;
	body: string;
	leak_title: string | null;
	status: 'draft' | 'approved' | 'rejected';
	decided_by: string | null;
	decision_note: string | null;
}

export interface DoorScore {
	door: Door;
	score: number;
	state: DoorState;
	components: Record<string, number>;
	reply_kind: ReplyKind | null;
	explanation: string;
	first_reply_minutes: number | null;
}

export interface Leak {
	door: Door;
	title: string;
	inputs: Record<string, number>;
	formula: string;
	sources: string[];
	severity: number;
	revenue_at_risk_monthly: number;
}

export interface PredictionResult {
	door: Door;
	gap_note: string;
	actual_minutes: number | null;
	actual_outcome: string;
	predicted_minutes: number | null;
	predicted_outcome: string;
}

export interface CoverageGap {
	door: Door | null;
	what: string;
	why: string;
}

export interface Report {
	ghosting_score: number;
	score_basis: string;
	doors: DoorScore[];
	leaks: Leak[];
	fixes: { door: Door | null; kind: string; title: string; body: string; leak_title: string | null }[];
	totals: { revenue_at_risk_monthly: number };
	formula: Record<string, string>;
	decay: Record<string, number>;
	predictions: PredictionResult[];
	coverage_gaps: CoverageGap[];
	caveats?: string[];
	generated_at: string;
}

export interface DnsFinding {
	record: string;
	present: boolean;
	value: string | null;
	verdict: string;
	detail: string;
}

export interface FrictionHint {
	code: string;
	detail: string;
	url: string | null;
}

export interface PublicCheckResult {
	domain: string;
	checked_at: string;
	dns: DnsFinding[];
	doors: DetectedDoor[];
	friction: FrictionHint[];
	pages_fetched: string[];
	coverage_gaps: string[];
}

export interface PublicCheck {
	id: string;
	cached: boolean;
	next_fresh_check_at: string;
	result: PublicCheckResult;
}

export interface TrustProvider {
	name: string;
	model: string;
	plan: string;
	open_weight: boolean;
	trains_on_inputs: boolean;
	configured: boolean;
	private_content_allowed: boolean;
}

export interface Trust {
	chain: TrustProvider[];
	usage: {
		provider: string;
		model: string;
		calls: number;
		cache_hits: number;
		failures: number;
		prompt_tokens: number;
		completion_tokens: number;
	}[];
	usage_by_task: Record<string, number>;
	paid_calls: number;
	since: string | null;
}

export interface Me {
	email: string;
	org_id: string;
}

export interface DomainRecord {
	id: string;
	domain: string;
	status: 'pending' | 'verified' | 'lapsed' | string;
	method: 'dns' | 'file' | null;
	verification_token: string;
	txt_record: string;
	well_known_url: string;
	verified_at: string | null;
	last_checked_at: string | null;
	team_notice_acked: boolean;
	cohort_consent: boolean;
	close_out_note: boolean;
	last_shop_at: string | null;
}
