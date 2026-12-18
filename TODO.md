# To do

The big question: can I watch somebody teach a foot sweep, see it happen in competition, and save both for Tuesday?

## Now
1. Get the full OutlierDB export from the other chat (6,358 records, 35,517 clips, 3,884 YouTube videos) onto the PC, build examples.sqlite from it, copy it to the NAS data folder and restart the app. Then stop the slow page pull
2. Resources that point at paid instructionals (no YouTube link) name the course and timestamp, so link them to videos in my library when I own them

3. Match examples show the same video over and over, like one foot sweep breakdown 5 times. Show each video once

## Waiting on Taylor
4. New copies of the 3 damaged videos in needs-new-copy.md

## Public videos
5. Keep the YouTube caption pull going until YouTube stops blocking it (only 22 videos so far)
6. Add the YouTube videos from OutlierDB's breakdowns to the front of the caption queue
7. After a good batch comes in, rebuild the index, copy it to the NAS and tag the new clips
8. B Team is on the channel list but near the end, so check it actually gets pulled

## Tags
9. Have subagents spot check a sample of the GPT mini tags and fix the bad ones with Claude
10. Old tags were made before the tagger was told to use the usual English names, so some titles say keylock or juji gatame. Retag titles if it bugs us

## Features
Each one can be its own PR.

### Make one real clip work
11. Paste a YouTube link. Take watch, share, live and Shorts links and read the start time if there is one. Two links to the same video find one source
12. Mark the start and end while watching. Let me adjust either time, preview and edit later. Reject a backwards range. A second moment in the same video keeps both
13. Give each moment a permanent ID that keeps the source, times, note and tags together. Rebuild the index and check old saved clips, notes and plans still open the right moment
14. Search notes and tags even without captions, using the move dictionary. A five second clip tagged foot sweep turns up even if nobody talks
15. Replay, loop, slower playback and a few seconds of lead in. Test YouTube and local video apart. Leaving a loop goes back to normal plan playback

### Browse competition footage
16. Store both athletes, event, date, sport, gi or no gi and the result if known. Leave unknowns blank. One event video can hold several matches and one match many clips
17. Match page with clips in order, timestamps, notes and tags. Tap a moment to open the whole match at that spot. A match with no clips still shows its source link
18. Athlete and event pages. Search either athlete, alternate spellings too. Tell the athlete doing the move from the opponent, and leave it unknown when it isnt clear
19. Split what the video shows (lesson or competition) from where it lives (NAS or YouTube) and filter each on its own. Keep my private library results
20. More like this. Rank by technique and position, then offer another athlete or instructor. Hide repeat windows of the same exchange

### Handle more sources
21. Preview a local JSON import. Count new, updated, duplicate, missing links and empty clip lists before writing anything. Keep the original export out of git
22. Import by source ID. Running the same file twice gives the same counts. Keep my edits, flag changed source notes for review and let me undo just that import
23. Links to outside players and course pages. Show the provider and the time to look for, and an outside link when it needs a subscription. Never send a NAS path or login token to a provider
24. A fix list for broken links, missing times and videos that went away. Fixing a link once fixes all its clips. Keep my notes when a video disappears
25. Tags for starting position, action, reaction and ending position. Allow more than one technique. Tell an attempt from a finish. Keep the original text next to the normal names

### Connect lessons to matches
26. Show in competition on a lesson and Teach me this on a match clip, matched on move and position. Say so when only one side exists
27. The coach cites lessons and competition examples apart, and brings up match examples in answers itself. Ask for five and get only the different ones it found. Keep the not in the library check
28. Use Compare for a lesson next to a match. Replay either without losing the other. On a phone stack the players and pause the first when the second starts
29. Show the exchange around a move. Step back to the setup and forward to the reaction. Keep other matches from the same event out of it
30. A study plan with a lesson, live examples and a drill. Swap a bad example without redoing the whole plan

### Organize practice
31. Folders in Saved. One clip can be in many folders. Removing a folder keeps the clips and notes
32. Reorder clips, add my own and play a folder as a playlist. Pick up at the last clip on another device
33. Voice notes with editable text. Typed notes still work. Ask before sending private audio anywhere
34. A practice log. Mark watched, tried in training or revisit. Write down what failed and link it to a clip
35. Use the practice log in Today's clip. Bring back moves I struggled with, let me snooze one and dont repeat yesterday's clip
36. A weekly review of what I studied, tried and still need to work on. Streaks and points are optional

### Later if useful
37. Suggest moments in silent footage. Start with ten exchanges marked by hand and measure missed moves, wrong suggestions and timing before scaling up. A person reviews an automatic label before the coach can cite it
38. Show which techniques show up together and link every count to its clips. Count matches apart from clips. No win rates when the library is only highlights
39. School accounts, weekly classes and shared curriculums only if the coach grows past just me. Test that students cant open my notes or private videos

### First release check
Take a silent five second clip and one private lesson. Find both by technique, play the exact moment, save them together, rebuild the index, then reopen both on the phone. Do it again with a missing technique and a broken outside link. The coach should explain each gap without making up evidence.

## Small stuff
40. Shut off the local test server on the PC when we're done testing

## Done
* The coach has its own address, bjj.tail071028.ts.net, and taylordorsett.com/bjj-coach goes there. The old truenas-nas address still works
* Full OutlierDB export in, 35,517 clips. Purple belt favicon. No more zooming into the ask box
* Renamed the repo to bjj-coach, so the link is taylordorsett.com/bjj-coach. The old /bjj_coach link forwards to it
* What's new shows a mix, two at most from one channel or instructor
* Fixed index and the last three PRs deployed to the NAS. Mussolini lock now says it isnt in the library. Phone layout redone in a chat app style. Real match examples added to search and answers
