# To do

The big question: can I watch somebody teach a foot sweep, see it happen in competition, and save both for Tuesday?

## Now
1. Buy the courses in docs/courses-to-buy.md, then rerun `python -m scripts.link_courses` and copy outlierdb/owned.json to the NAS

## Waiting on Taylor
4. New copies of the 3 damaged videos in needs-new-copy.md

## Public videos
5. Keep the YouTube caption pull going. It takes turns across channels and waits out YouTube's limits on its own. Check youtube-fetch.log now and then. Every paid instructional already has a Whisper transcript, this is only for public YouTube videos
7. After a good batch comes in, rebuild the index, copy it to the NAS and tag the new clips

## Tags
9. One tag list for everything: the OutlierDB technique tags in bjj-transcripts/outlierdb/tags.txt. scripts/lesson_tags.py maps lesson chapters onto it in lesson-tags.sqlite, and the coach's evidence already reads it. Run the scan on all chapters once the chapter batch is done, then copy lesson-tags.sqlite to the NAS next to lessons.sqlite
10. Copy a fresh lessons.sqlite and lesson-tags.sqlite to the NAS when the chapter batch is done, so Together shows every chapter
12. Retire the old tagger (position, kind, title and the 1 to 5 score). The tagcheck fix file in bjj-transcripts/tagcheck gets dropped with it

## Later if useful
37. Suggest moments in silent footage. Start with ten exchanges marked by hand and measure missed moves, wrong suggestions and timing before scaling up. A person reviews an automatic label before the coach can cite it. This starts with you marking moments on a few silent clips

<!-- keeps the numbers -->
39. School accounts, weekly classes and shared curriculums only if the coach grows past just me. Test that students cant open my notes or private videos. Waits until someone besides you uses it

## First release check
Take a silent five second clip and one private lesson. Find both by technique, play the exact moment, save them together, rebuild the index, then reopen both on the phone. Do it again with a missing technique and a broken outside link. The coach should explain each gap without making up evidence.

## Done

* Techniques together shows the chapters of my instructionals that teach the move, next to what shows up with it in matches
* Athlete, event, year, gi, weight and belt filters in Together and search
* The caption pull starts with OutlierDB's breakdown videos and takes turns across channels, so B Team gets pulled too
* Breakdowns of paid courses I own play from my copy at the same moment (215 of them), and the rest are listed in docs/courses-to-buy.md
* Light and dark switch by Log out, belt logo next to the title, and wider pages on tablets and desktops
* Techniques together uses every OutlierDB tag as is, not just the move names we knew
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
