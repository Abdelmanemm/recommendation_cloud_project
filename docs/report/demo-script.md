# Demo script (R3)

The live demo on **15 Dec**, on **https://recomart.azteac.com**. It takes
**13 minutes**, plus questions. Every number here is from the final report,
`docs/report/report.md`. The section number is in brackets.

If the server or the network fails, play the **backup video** instead (see
"If something goes wrong"). It shows the same flow.

---

## Before the day

**The day before (14 Dec)**

- [ ] Each presenter has their part (fill in the "Who" column below).
- [ ] Two timed rehearsals on the live server (log at the end).
- [ ] The backup video `RecoMart_Demo.mp4` is on the presenting laptop **and**
      on a USB stick. It has been watched once from start to end.
- [ ] The report PDF is on the laptop, open at the dataset table (1), the
      architecture figure (2) and the R1 table and chart (6).

**One hour before**

- [ ] Open `https://recomart.azteac.com/api/health`. It must say
      `"status":"ok"`, `"database":"ok"`, and list 6 models.
- [ ] Open the site in a **private window** (so no old login is saved), and
      check that the home page shows "Trending right now".
- [ ] Sign in once with the prepared user account and check that its home page
      has "Recommended for you", "Picked for you based on your taste" and
      "People with similar taste also liked". Then sign out.
- [ ] Have the two passwords ready (see "Accounts"). Don't type them where
      the audience can read them; the password field is masked.
- [ ] Zoom the browser to 110% so the back of the room can read it.
- [ ] Nobody runs the trainer today. It uses both CPUs and slows the site.

## Accounts

| Account | What it is for | Where the password is |
|---|---|---|
| **Fresh sign-up**, for example `demo.1512@example.com` | The live new-user part (cold start). Use a new address each run: an address can be registered once. | Make one up on the day. |
| **Prepared user**, `video.12141253@example.com` | Backup for the rating part, and to show the M4 row. It rated 5 coffee items (in the backup video) and the models were retrained on 14 Dec, so it has all five rows. | `demo-user-credentials`, in the project folder next to the repo (not in Git). |
| **Admin**, `admin@rec-cloud.app` | Adding a new item. | On the server: `/srv/rec-cloud/admin-credentials` (`ssh rec-cloud`). |

**Known issue (won't fix):** the "Admin" button shows for every signed-in
account. Only the admin account can add an item; the others get "This account
is not an admin". Don't click it with a user account during the demo.

**The login lasts one hour.** If a page says "Your session has ended", sign in
again.

---

## The script

| # | Time | Part | Who |
|---|---|---|---|
| 1 | 0:00 to 2:00 | Problem, data and design | |
| 2 | 2:00 to 3:00 | Guest | |
| 3 | 3:00 to 5:00 | New user (cold start) | |
| 4 | 5:00 to 7:00 | Help Me Choose (M2) | |
| 5 | 7:00 to 9:00 | Item page (M3) | |
| 6 | 9:00 to 11:00 | Ratings change the lists (M5, H1) | |
| 7 | 11:00 to 12:00 | Admin adds a new item (item cold start) | |
| 8 | 12:00 to 13:00 | Results and server | |

### 1. Problem, data and design (2 min)

**Show:** the report PDF: the dataset table (1), then the architecture
figure (2).

**Say:**

> RecoMart is an online grocery shop that recommends products. It uses five
> recommendation approaches and a hybrid that mixes them, and it runs in Docker
> on an AWS server.
>
> The data is Amazon Reviews 2023, Grocery and Gourmet Food, the 5-core file.
> It is too big for our server, so we took a random 15% of users: about
> 60,700 users, 108,700 items and 588,700 ratings. We split each user's ratings
> by time: the oldest to train, the newest to test, so we always predict the
> future from the past.
>
> The system is five containers on one EC2 server behind Cloudflare: the
> website, the API, the database, and two jobs that load the data and train the
> models. The trainer writes a new model version, and the API switches to it
> within 30 seconds, with no restart.

### 2. Guest (1 min)

**Do:** open the site in a private window. Scroll to "Trending Products".

**Point at:** the "Trending right now" row and its reason under each item.

**Say:**

> A visitor who is not signed in sees only "Trending right now": the most-rated
> items. This is our popularity baseline. It is the same for everyone, and it
> is what every model is compared with.

### 3. New user: cold start (2 min)

**Do:**

1. Click **Sign Up**. Enter the fresh address and a password twice.
2. Choose age group **25-34**, gender **Female**, city **Cairo**.
   Click **Create Account**.
3. Scroll to "Recommended Products".

**Point at:** "Recommended for you", with the reason "Popular with people like
you" under the items. The banner says "Rate 5 items you know…".

**Say:**

> We know nothing about this user yet: zero ratings. This is the user cold
> start. At sign-up we ask the age group, gender and city, so the hybrid uses
> M1, the demographic model: the items most liked by people in the same group,
> plus popular items.
>
> One honest note: the dataset has no age, gender or city, so we generated
> them. M1 shows how the method works, not real tastes.

**If asked why there is no separate "Popular with people like you" row:** with
zero ratings, the hybrid list is exactly the demographic list, and the website
doesn't show the same list twice. The row appears once the lists differ.

### 4. Help Me Choose: M2 knowledge-based (2 min)

**Do:** click **Help Me Choose** in the top bar. Category **Coffee**, maximum
price **20**. Click **Find Products**.

**Point at:** the list of best matches, each with "Matches your choices".

**Say:**

> This is M2, the knowledge-based model. The user says what they want: a
> category, a brand, a price range. We keep only the matching items and rank
> them by a smoothed average rating, so an item with a single 5-star rating
> doesn't beat one with hundreds of ratings at 4.6. It needs no history at all,
> so it works for a new user and for a guest.

### 5. Item page: M3 content-based (2 min)

**Do:** close the dialog. In **Find Your Products**, search
`death wish coffee` and open **Death Wish Coffee Blue and Buried**.
Scroll down to **Similar items**.

**Point at:** the details, then the similar items with the reason "Similar to
this item". They are mostly other Death Wish coffees and flavoured ground
coffees.

**Say:**

> This is M3, the content-based model. Each item is turned into a TF-IDF vector
> from its title, category, brand and description, and similar items are the
> ones with the highest cosine similarity. It works from the item text alone:
> it needs no ratings, which is why it can handle new items.

### 6. Ratings change the lists, with no retraining (2 min)

**Do:**

1. Close the item. In **Find Your Products**, choose category **Coffee**.
2. Open the first 5 items one by one. For each, click the **fifth star**, wait
   for "Your recommendations are updated", and close it.
3. Scroll back to "Recommended Products". The top bar now says "5 ratings".

**Point at:** in "Recommended for you", the reasons are now
"Picked for you based on your taste" and "Similar to items you rated highly".
A new row "Picked for you based on your taste" has appeared.

**Say:**

> After five ratings the home page changed straight away, **with no
> retraining**. The hybrid now mixes M5, matrix factorization, and M3. M5
> "folds in" the new user: it keeps the item vectors fixed and solves only this
> user's vector from their five ratings, which takes milliseconds. M3 adds
> items similar to the ones they rated highly. The hybrid combines the lists by
> their positions, with weights that depend on how many ratings the user has.
>
> One row is still missing: "People with similar taste also liked", from M4,
> item-based collaborative filtering. M4 has no fold-in, so it needs a retrain
> to know this user.

**Optional (if time):** sign out, sign in with the **prepared user**, and show
the "People with similar taste also liked" row (reason "Customers like you
also liked this"). The models were retrained after that account rated.

### 7. Admin adds a new item: item cold start (1 min)

**Do:**

1. Sign out. Sign in as **admin**. Click **Admin**.
2. Fill in: a product name (for example "Demo Day Ethiopian Yirgacheffe Light
   Roast Whole Bean Coffee"), category
   `Grocery & Gourmet Food > Beverages > Coffee > Whole Coffee Beans`,
   brand, price and a one-line description. Click **Add Product**.
3. Close the dialog. Search the brand you typed and open the item.
   Scroll to **Similar items**: the reason is "From the same category".

**Say:**

> A new item can be browsed and rated at once. The models haven't seen it, so
> its similar items come from its category. That is the item cold start.

**Then show the "after":** search `RecoMart Roasters` and open
**RecoMart Roasters Colombian Supremo Medium Roast Ground Coffee, 12 oz**. We
added it on 14 Dec and retrained once, so its similar items now come from M3:
"Similar to this item".

> After the next retrain, which takes about five minutes, M3 knows the new
> item from its text alone, with zero ratings. Now it has real similar items,
> and it can reach users through the M3 part of the hybrid. We never retrain
> during a demo, because it uses both CPUs.

### 8. Results and server (1 min)

**Do:** open `https://recomart.azteac.com/api/health`. Then the R1 table and
chart in the report (6).

**Say:**

> The health check shows the database and the six models are loaded, and the
> model version.
>
> On the test set the hybrid is best on every ranking metric: NDCG@10 of
> 0.0148, about 16% above the best single model, M3, at 0.0127, and about three
> times popularity. M5 has the best rating error, an RMSE of 1.2919. The
> numbers are small because there are 108,733 items and about one liked test
> item per user, so we compare the models with each other.

---

## If something goes wrong

| Problem | What to do |
|---|---|
| The site doesn't load, or `/api/health` isn't `ok` | Play the backup video. Explain over it; it follows this script. |
| The site is slow (more than 5 s for a page) | Keep talking over the loading. If it keeps up, switch to the video at the current part. |
| "This email is already registered" | Use another fresh address. |
| "Your session has ended. Please sign in again." | The one-hour login ran out. Sign in again. |
| The rating part doesn't change the lists | Sign in with the **prepared user** and show its rows. |
| "This account is not an admin" | You are signed in with a user account. Sign out and sign in as admin. |
| The new item doesn't show in search | Search its brand; with "Most rated" sorting, a new item (0 ratings) comes last among items with the same words. |

**The backup video** (`RecoMart_Demo.mp4`, next to the report, not in Git):
about 4 minutes, no voice, a caption for each step. Order: title and
architecture, guest, sign-up, Help Me Choose, item page, 5 ratings, admin adds
an item, the item before the retrain, the item after the retrain, `/api/health`,
the R1 chart.

---

## Rehearsal log

Rehearse twice on the live server, with a timer, each presenter doing their
own part.

| Run | Date and time | Total time | What went wrong | Fix |
|---|---|---|---|---|
| 1 | | | | |
| 2 | | | | |

Questions practice for after the demo is in R4: `docs/report/study-guide.md`.
