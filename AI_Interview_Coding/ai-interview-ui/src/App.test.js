import { render, screen } from '@testing-library/react';
import App from './App';

jest.mock('livekit-client', () => ({
  createLocalTracks: jest.fn(),
  Room: jest.fn().mockImplementation(() => ({})),
  RoomEvent: {},
  Track: { Kind: { Audio: 'audio', Video: 'video' } },
}));

test('renders observer and interviewee join options on the welcome screen', () => {
  render(<App />);
  expect(screen.getByText(/welcome to your ai interview/i)).toBeInTheDocument();
  expect(screen.getByText(/interviewee \(camera \+ coding \+ proctoring when applicable\)/i)).toBeInTheDocument();
  expect(screen.getByText(/observer \(listen-only while an interviewee is in the room/i)).toBeInTheDocument();
});
