import type { Door, ReplyKind } from './api/types';

export const DOOR_ORDER: Door[] = [
	'demo_form',
	'sales_inbox',
	'chat_widget',
	'trial_signup',
	'support_inbox'
];

export const DOOR_LABEL: Record<Door, string> = {
	demo_form: 'Demo form',
	sales_inbox: 'Sales inbox',
	chat_widget: 'Chat widget',
	trial_signup: 'Trial signup',
	support_inbox: 'Support inbox'
};

export const DOOR_KNOCK: Record<Door, string> = {
	demo_form: 'Fills in the demo request form as a qualified buyer',
	sales_inbox: 'Emails a pricing and SSO question to the published sales address',
	chat_widget: 'Asks the chat widget ten questions your own site answers',
	trial_signup: 'Starts a free trial and waits for the verification email',
	support_inbox: 'Emails a how-to question to the published support address'
};

export const REPLY_LABEL: Record<ReplyKind, string> = {
	human: 'Person',
	auto_reply: 'Auto-reply',
	bot: 'Bot',
	marketing: 'Marketing',
	bounce: 'Bounce',
	unknown: 'Unclassified'
};

export const DOOR_STATE_LABEL: Record<string, string> = {
	pending: 'Waiting to knock',
	knocking: 'Knocking',
	watching: 'Watching for replies',
	answered: 'Answered',
	ghosted: 'Ghosted',
	blocked: 'Blocked',
	failed: 'Could not test',
	not_found: 'Not found'
};

export const SHOP_STATE_LABEL: Record<string, string> = {
	draft: 'Waiting for your review',
	approved: 'Approved, starting',
	knocking: 'Knocking on doors',
	watching: 'Watching for replies',
	adjudicating: 'Checking answers',
	reported: 'Report ready',
	closed: 'Closed',
	failed: 'Stopped'
};
