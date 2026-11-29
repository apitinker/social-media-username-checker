# social-username-checker

**Get your free API key: https://sociallens.dev/register** (250 free reads, no credit card)

Check which social networks a username exists on, with one command. Powered by the [SocialLens API](https://sociallens.dev).

Useful when you are about to register a brand and want the same @ on every network, or when you want to verify where a creator is present.

## Quick start

You need Python 3.8 or newer.

```bash
pip install -r requirements.txt
export SOCIALLENS_API_KEY="YOUR_API_KEY"
python username_checker.py --username nike
```

On Windows PowerShell, set the key with `$env:SOCIALLENS_API_KEY = "YOUR_API_KEY"`.

The key is read only from the `SOCIALLENS_API_KEY` environment variable. Never paste it into the code.

## Example output

```
Username: @nike

Network    Exists    Followers
---------  ------  -----------
tiktok     yes       7,412,903
instagram  yes     302,118,455
youtube    yes       2,140,000
x          yes       9,876,201
reddit     yes             n/a
facebook   yes      39,204,117
linkedin   yes       6,318,772
threads    yes       4,905,336
pinterest  yes       1,022,418

Found on 9 of 9 networks. Reads used: 9.
```

The numbers above are illustrative. Run the command to get the live ones.

## Options

| Flag | Required | What it does |
|---|---|---|
| `--username` | yes | Username to check, with or without the @ |
| `--networks` | no | Limit the check to some networks, separated by spaces or commas. Default: all 9 |

```bash
# Only three networks = only 3 reads
python username_checker.py --username nike --networks tiktok instagram x

# Commas work too
python username_checker.py --username nike --networks tiktok,instagram,x
```

## Supported networks

All 9 networks covered by the SocialLens API:

| Network | Value for `--networks` |
|---|---|
| TikTok | `tiktok` |
| Instagram | `instagram` |
| YouTube | `youtube` |
| X (Twitter) | `x` |
| Reddit | `reddit` |
| Facebook | `facebook` |
| LinkedIn | `linkedin` |
| Threads | `threads` |
| Pinterest | `pinterest` |

## Cost

Every network checked costs 1 read of the API. Checking all 9 networks = 9 reads, so the 250 free reads cover 27 full checks.

* A "no" is still an answer from the API, so it also costs 1 read.
* Errors cost 0 reads (temporarily unavailable, not supported, rate limited).
* Use `--networks` to check only the networks you care about and spend fewer reads.

The checks run in parallel, one request per network. The API allows 60 requests per minute per key. If you hit that limit, the tool waits the time the API asks for and tries again.

## What the Exists column means

| Value | Meaning |
|---|---|
| `yes` | The username exists on that network |
| `no` | No public profile with that username was found |
| `temporarily unavailable` | The network could not be read right now. Try again later, the other networks are not affected |
| `not supported` | The API does not support that network for this check |
| `rate limited` | Too many requests in one minute, even after waiting. Try again in a minute |
| `no credits` | Your reads ran out before this network was checked |

## Good to know

* **Reddit** is checked as a subreddit (r/name), not as a user account. The name is case sensitive (AskReddit is not askreddit), and the API does not return the subscriber total yet, so Followers shows `n/a`.
* **LinkedIn** is checked as a company page.
* **Private profiles** count as existing. Followers shows `n/a` when the profile hides its numbers.
* A "no" means no public profile was found. Networks can still reserve or block a name, so confirm on the network itself before you count on a handle being free.

## Errors

| Message | What to do |
|---|---|
| `no credits left, get more at https://sociallens.dev` | Your reads are used up. Buy a pack to keep checking |
| `check your SOCIALLENS_API_KEY` | The key is missing, wrong or revoked. Export it again |
| `confirm the email of your SocialLens account, then run again` | Your account email is not confirmed yet. Confirm it and run again |

## Learn more

* Guides and use cases: https://sociallens.dev/blog
* API docs: https://sociallens.dev/docs

## License

MIT. See [LICENSE](LICENSE).
