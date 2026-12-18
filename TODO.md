# To do

The big question: can I watch somebody teach a foot sweep, see it happen in competition, and save both for Tuesday?

## Now
1. Resources that point at paid instructionals (no YouTube link) name the course and timestamp, so link them to videos in my library when I own them

## Waiting on Taylor
4. New copies of the 3 damaged videos in needs-new-copy.md

## Public videos
5. Keep the YouTube caption pull going. About 55 so far and YouTube makes it wait an hour at a time. Every paid instructional already has a Whisper transcript, this is only for public YouTube videos
6. Add the YouTube videos from OutlierDB's breakdowns to the front of the caption queue
7. After a good batch comes in, rebuild the index, copy it to the NAS and tag the new clips
8. B Team is on the channel list but near the end, so check it actually gets pulled

## Tags
9. The spot check of 500 clips found about 3 in 10 with a wrong position, kind or title, over half the titles longer than 6 words, and 91% scored 4 or 5. Fix the prompt first: guard retention goes to the bottom player's guard, other is a last resort, ignore the course name, a hard 6 word limit and example clips for each score. Then try it on the same 500 before retagging all 45k
10. A fix file is ready with 1,813 changes, 385 from the sample and 1,428 move names like juji gatame to armbar. It and the report are in bjj-transcripts/tagcheck. Apply it to the live tags with the app stopped, or skip it if we retag

## Features
### Later if useful
37. Suggest moments in silent footage. Start with ten exchanges marked by hand and measure missed moves, wrong suggestions and timing before scaling up. A person reviews an automatic label before the coach can cite it
39. School accounts, weekly classes and shared curriculums only if the coach grows past just me. Test that students cant open my notes or private videos

37 needs ten exchanges marked by hand before anything gets built, so it starts with you marking moments on a few silent clips. 39 waits until someone besides you uses it.

### First release check
Take a silent five second clip and one private lesson. Find both by technique, play the exact moment, save them together, rebuild the index, then reopen both on the phone. Do it again with a missing technique and a broken outside link. The coach should explain each gap without making up evidence.

## Small stuff
40. Shut off the local test server on the PC when we're done testing

## Done
* Import a local OutlierDB JSON with a preview first, keyed on its ids, with review and undo per import
* Watch on links for paid and outside videos that name the provider and the time, and a Fix list for dead links and lost saved clips
* Richer tags on your own moments: start and end position, moves, the reaction, attempt or finish
* In competition on lessons and Teach me this on match clips, side by side with its own replay, and stepping through an exchange on the match page. The other session already made the coach cite lessons and matches apart, so 27 was done there
* Study plans with live examples, a drill and Swap on each step
* Folders in Saved, folders as playlists that pick up where you left off on any device, and your own moments in folders
* Voice notes on saved clips and moments. Write it out asks every time before audio leaves the NAS
* A practice log, Today's clip bringing back what you struggled with, a snooze and no repeats, and a weekly review
* Techniques together: what shows up with a move, by clip and by match, every count opens its clips, no win rates
* Paste any YouTube link and mark moments in it with notes and tags. Moments and saved clips keep working after an index rebuild. Your moments show up in search by any name of the move
* Replay, loop, slow motion and lead in on the player, tested on mp4, mkv and YouTube
* Match details (athletes, event, date, gi, result), a match page with every clip in order, athlete and event pages, a lesson or competition filter apart from where the video lives, and Similar on every card
* Match examples show each video once, with its other good moments as times you can tap
* The coach has its own address, bjj.tail071028.ts.net, and taylordorsett.com/bjj-coach goes there. The old truenas-nas address still works
* Full OutlierDB export in, 35,517 clips. Purple belt favicon. No more zooming into the ask box
* Renamed the repo to bjj-coach, so the link is taylordorsett.com/bjj-coach. The old /bjj_coach link forwards to it
* What's new shows a mix, two at most from one channel or instructor
* Fixed index and the last three PRs deployed to the NAS. Mussolini lock now says it isnt in the library. Phone layout redone in a chat app style. Real match examples added to search and answers
