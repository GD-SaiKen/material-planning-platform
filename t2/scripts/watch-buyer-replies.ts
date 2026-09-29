#!/usr/bin/env node
import { startBuyerReplyWatchLoop, watchBuyerRepliesAndContinue } from '../src/workspace/buyer-reply-watch.js'

if (process.argv.includes('--loop')) {
  startBuyerReplyWatchLoop({
    onTick(outcome) {
      if (outcome === 'unchanged') return
      console.log(`watch-buyer-replies: ${outcome}`)
    },
    onError(err) {
      console.error(`watch-buyer-replies: ${err instanceof Error ? err.message : String(err)}`)
    },
  })
} else {
  const outcome = await watchBuyerRepliesAndContinue()
  console.log(`watch-buyer-replies: ${outcome}`)
}
