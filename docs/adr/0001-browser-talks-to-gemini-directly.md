# The browser talks to Gemini directly, with a locked single-use pass

The demo call's audio goes straight from the visitor's browser to Gemini Live, not through our server. The
server hands out a pass that opens one call, expires in minutes, and has the model, instructions, voice and
tools locked into it. The API key never leaves the server.

We chose this over a phone provider, which costs money per call and needs visitors to give a phone number,
and over relaying audio through our own server, which would need a machine that is always running. The cost is
that our server doesn't see the conversation. The browser sends the transcript once at the end, so a visitor
could send a made-up one. That is harmless here because the result is shown only to them and never stored.
A product with real seniors would need the transcript to come from the server side.
