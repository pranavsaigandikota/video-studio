# FilmasticAI: how to use it

Everything runs on this PC. Nothing you add or make is uploaded.

## Set it up, once

Double-click **Set up FilmasticAI.bat** and answer its questions. It gets everything, which takes hours. If you close it, the next run carries on. **Check setup.bat** shows what is still missing.

## Open it

1. Open the `FilmasticAI` folder. It is still called `VideoStudio` if you installed the app under its old name, Video Studio.
2. Double-click **Start FilmasticAI.bat**.
3. Your browser opens http://127.0.0.1:8191. Wait until the top of the page says **Ready**.

Two small minimized windows stay open while it runs. To close the app, double-click **Stop FilmasticAI.bat**. Don't close the windows while a video is being made: cutting the graphics card off at full load made its driver log errors.
Close games and other heavy graphics programs before you render.

### Run it cooler

Double-click **Run cooler.bat** and press **Yes** when Windows asks about NVIDIA's tool. It limits the graphics card to 200 W until the PC restarts.
On this PC filming then ran at 64 to 67°C instead of 73 to 74°C, and shots took about 15% longer. Games are limited too until you restart.

## Make a video from an idea

1. Open **Make a scene**.
2. Under **Start with an idea**, write anything from one sentence to a whole screenplay. Whatever you leave out is decided for you. Lines in "quotes" are used word for word if they have 14 words or fewer.
3. Want certain people in it? Press **Add a person**. Give a name, and any of: a few words about them, a photo, a voice recording of about 10 seconds. Only use yourself or people who agreed, and tick the box.
4. Pick a length and a quality, and press **Write it and make the video**.

**Draft or Best?** A draft is filmed at 720p with a faster version of LTX-2.5: about 2 minutes a shot on a 16 GB card instead of 4 to 12. Faces are rougher and mouths open wider than in the best quality. A draft shot is checked but never filmed again, so its mistakes stay in and are listed under the shot. Make a draft first to see whether the story, the people and the camera angles work, then make it again in Best. The second film is new: it doesn't reuse the draft's pictures. If your card has less than 16 GB, the app starts on Draft.

You can queue several ideas in a row and walk away.

The app then does all of this by itself:

1. Writes the script twice, the second time as a strict editor, and picks the camera angles.
2. Makes the people, the rooms and one opening picture per shot. Later shots continue from the first one, so seats, clothes, objects and light stay alike.
3. Checks each opening picture and remakes it if there are extra people, a third hand, the same person twice, the wrong skin tone, hair or sleeves, or someone looking at the camera.
4. Records every line with DramaBox, in one voice per person, cuts off stray words around a line, and records it again if a word is wrong.
5. Films each shot with the lips following the recording: with MiniMax H3 at 1344x768 if you installed it, otherwise with LTX-2.5 at 1920x1080. A draft is always LTX-2.5 at 720p.
6. Watches each shot for the same mistakes, for lips that don't move with the words, and for sudden jumps. A bad shot gets up to two new takes, and the best one is kept.
7. Joins everything, adds the laughs and the sound of the room, and finishes it in full HD.

The result is in the `Finished videos` folder, one folder per video, with every clip and the script next to it.

If a shot still has a problem after that, the app says **Worth a look** under it.

To read or change the script first, press **Only write the script**. It fills in the form below, where you can change every shot before you press **Make the scene**.

The checks miss some things. Always watch the video yourself, and press **Redo shot** under any shot you don't like.

Name the objects that matter, such as "a cup of coffee" or "an old photograph on the table". The app keeps them in view.
It shows them lying on the table, not being put down or handed over: moving pictures change while they are filmed.

Good ideas are specific: "Two coworkers in a hardware shop argue about who keeps moving the ladder. Their quiet boss has been napping on the shelves. Dry humour."

The script writer (Qwen 3.8 on a 16 GB card, one to five minutes per script) needs **Ollama**. Start FilmasticAI.bat opens it if it isn't running.

## Make a scene by hand

1. Open **Make a scene** and go to the second form.
2. Under **Start from**, pick an example to change, or **Blank page**.
3. Fill in **Look and mood**: the kind of show, the light and the colours.
4. Fill in **How people talk**, for example "in a relaxed, natural conversational tone with quick comic timing".
5. Under **Cast**, add each person:
   - Name, appearance and clothes
   - A short description that sets them apart, such as "The tall man with big glasses"
   - Their voice, such as "a warm, teasing voice with a light Cuban accent"
   - A photo if you want a real person. Only use yourself or people who agreed.
   - A recording of about 10 seconds if you want a certain voice. Clear speech, no music. The same rule applies: yourself or people who agreed.
   - For something that must stay the same, such as a bag, set Type to **Object**.
6. Under **Shots**, add one box per camera angle:
   - **Place:** use exactly the same words for every shot in the same place. That is what keeps the set and light matching.
   - **Who is in it:** names separated by commas, in order from left to right.
   - **Action:** one simple thing.
   - **Seen only from behind:** the person whose back is to the camera in an over-the-shoulder shot.
   - **Set name:** give every camera side of one room the same name, so the shots cut straight from one to the next.
   - **Camera:** one of the angles below.
   - **Dialogue:** `Name: words`. To say how it is spoken, `Name (speaks dryly): words`. Start with "speaks": other words were sometimes read out loud. For a voice-over, `Name (narrating): words`.
   - **Sound:** for a laugh track, "right after the line a live studio audience bursts into warm laughter".
   - **Seconds:** only used for shots without speech. Shots with dialogue get the length their recording needs.
7. Tick the photo box if you added photos, then press **Make the scene**.
8. Watch it under **Your videos**. The shots are joined for you at the end.
9. If one shot looks wrong, press **Redo shot** under it. The others stay as they are.

Allow about 8 minutes for a 5-second shot, more for longer shots, and more again if some need another take. If MiniMax H3 is installed the app films with it, because it kept people looking at each other in the side-by-side tests. Otherwise it films with LTX-2.5.

MiniMax H3's licence does not cover use in the US, the EU, the UK or South Korea. It doesn't allow showing its films there either. For a film you want to put online, or if you use this PC there, film with LTX-2.5 instead: 1080p, about 6 to 8 minutes a shot. Close the app, then type this in PowerShell in the FilmasticAI folder:

```powershell
$env:FILMASTIC_FILM_WITH = "ltx"; & ".\Start FilmasticAI.bat"
```

The next normal start uses H3 again.

### Camera angles that look like real television

| Shot | What to write in Camera |
|---|---|
| Opening view of the room | "Wide shot of the room from the side, 35mm lens." |
| Someone talking to another person | "Over-the-shoulder shot, 65mm lens.", with the listener under **Seen only from behind** |
| A reaction or an important line | "Close-up from the chest up, 85mm lens." |
| A third person joining in | "Medium shot, 50mm lens." |
| The ending | "Medium two-shot from the side, 50mm lens." |

- Keep each person on the same side of the picture all the way through. Then they look at each other across the cuts.
- Give everyone a small, plain thing to do, and say where their hands are: "both hands in his pockets", "both hands resting on the table". Hands around a cup hide the cup.
- Avoid pens, coins and keys: they came out as a third hand. Keep papers, photos and phones still: when they are turned or handed over, what's on them changes.
- Describe what the opening picture shows. If the words don't match it, the shot can jump to another view.
- Keep the camera still. The app does this by itself unless you ask for a move, such as "slow push in". Handheld movement makes faces melt.
- Give each camera side its own background, just like a real room.

## Swap a person in a video

1. Open **Swap a person**.
2. Add the clip, and a sharp, well-lit photo of the new person facing the camera.
3. Say who to replace, such as "man in the white shirt", and what happens in the clip.
4. Start with 5 seconds, 512p and Fast.
5. Press **Check who gets replaced**. If the right person is highlighted, press **Looks right, render it**.

A 4-second clip took about 7 minutes. The clip's own sound is kept.

## What gives the best results

- One person speaking per shot, with one short line of up to about 10 words.
- Over-the-shoulder shots for most of the dialogue.
- Don't describe mouths or lips. It makes people exaggerate.
- Two people at most in a shot where someone speaks.
- Try one or two shots before a long scene.

## If something goes wrong

- **"The app isn't running":** double-click Start FilmasticAI.bat again.
- **"ComfyUI is starting" for over 2 minutes:** double-click **Stop FilmasticAI.bat**, then start again.
- **A render failed or was stopped:** press **Continue**. Finished shots are kept.
- **"Paused" because of heat:** nothing to do. If the graphics card stays at 82°C, the app stops and carries on by itself once it has cooled to 62°C.

The working files of every job, including older videos, are in `output\studio`.
If you share a video, say that it was made with AI.
