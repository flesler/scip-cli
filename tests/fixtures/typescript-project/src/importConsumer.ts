import { FORMAT_MESSAGE, readMessage as read } from './importSource';
import type { Message } from './importSource';

export function renderMessage(message: Message) {
  return FORMAT_MESSAGE + read() + message.text;
}
