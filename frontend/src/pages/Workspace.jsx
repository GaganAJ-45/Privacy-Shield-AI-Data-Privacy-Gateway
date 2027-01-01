import { useOutletContext } from 'react-router-dom'
import ChatContainer from '../components/chat/ChatContainer'

export default function Workspace() {
  const context = useOutletContext()
  return <ChatContainer {...context} />
}
