import type { Metadata } from "next";
import { getModel } from "@/lib/data";
import { REPO_URL, SITE_NAME } from "@/lib/site";
import { SectionTitle } from "@/components/ui";

export const metadata: Metadata = { title: "About", description: "Data sources, methods and limits." };

const link = "font-medium text-accent underline underline-offset-2";

export default function AboutPage() {
  const m = getModel();
  return (
    <div className="max-w-2xl leading-7 [&_li]:text-muted [&_p]:mt-3 [&_p]:text-muted">
      <h1 className="text-2xl font-bold tracking-tight">About {SITE_NAME}</h1>
      <p>
        {SITE_NAME} publishes a prediction for every NBA game before it starts, then grades the prediction against the final score, in public. The point
        isn&apos;t to beat the sportsbook. It&apos;s to show how good an independent model actually is, with the record to back it up.
      </p>

      <SectionTitle>What you get for each game</SectionTitle>
      <ul className="mt-2 list-disc space-y-1 pl-5">
        <li>A win probability for each team and a projected score.</li>
        <li>A spread pick and an over/under pick, made against the sportsbook&apos;s posted line, each with a probability.</li>
        <li>
          Projected minutes, points, rebounds and assists for each team&apos;s key rotation players, and the three added together. Players come from
          the teams&apos; current rosters, so openers, trades and free agency are covered. A rookie or new player with no history is shown at the
          average for his position and labeled as such.
        </li>
        <li>The rotation players on the injury report, since availability is the biggest thing that moves an NBA game.</li>
      </ul>

      <SectionTitle>How the predictions are made</SectionTitle>
      <p>
        Three kinds of model are averaged: a logistic regression, a ridge regression and gradient-boosted trees. Win probability, margin and total points
        each get their own set.{m ? ` They learn from ${m.featureCount} inputs and ${m.trainedOnGames.toLocaleString()} past games.` : ""}
      </p>
      <ul className="mt-2 list-disc space-y-1 pl-5">
        <li>
          Team form: offensive and defensive rating, pace and the four factors (shooting, turnovers, rebounding, free throws) plus three-point
          shooting and volume, as recent-weighted averages that carry across seasons.
        </li>
        <li>Team strength: an Elo rating that moves with margin of victory and relaxes toward average each offseason.</li>
        <li>
          Schedule: rest days, back-to-backs, three games in four nights, road trips, travel distance, time zones, and Denver and Utah&apos;s altitude.
        </li>
        <li>
          Availability: each rotation player&apos;s value (from box-score production and expected minutes) counted as available or missing, and
          whether a star is out.
        </li>
      </ul>
      <p>
        <strong className="text-fg">The model never sees sportsbook lines.</strong> They are used only to make spread and total picks and to grade
        against. That keeps the model an independent opinion, and the comparison honest.
      </p>

      <SectionTitle>How grading works</SectionTitle>
      <ul className="mt-2 list-disc space-y-1 pl-5">
        <li>Predictions refresh through the day as injury news comes in and lock at tip-off. A locked prediction is never changed.</li>
        <li>A game with no prediction at tip-off is never predicted late and never graded.</li>
        <li>Each pick is a hit, miss or push against the final score, using the line that was locked with the prediction.</li>
        <li>
          Player projections have no market lines to grade against, so a projection is a hit when the player reaches it: his actual is equal to or higher
          than the projection. Falling short is a miss, and a player who doesn&apos;t play is void. Projections are expected values and big games are rarer
          than quiet ones, so players reach theirs somewhat less than half the time.
        </li>
        <li>
          Games marked &quot;Replay&quot; were predicted afterward by a model trained only on earlier seasons, using the closing line. They are a fair
          test but not a live record, and they are labeled everywhere they appear.
        </li>
      </ul>

      <SectionTitle>Limits</SectionTitle>
      <ul className="mt-2 list-disc space-y-1 pl-5">
        <li>In testing the model is slightly less accurate than the sportsbook and has no edge on spreads or totals.</li>
        <li>
          It only knows what is on the injury report when the prediction is made. A late scratch or a surprise rest day can change a game after the
          pick is locked.
        </li>
        <li>Player projections assume the player plays, and can&apos;t foresee a blowout that cuts minutes or an in-game injury.</li>
        <li>Early in a season the over/under projections run low, because the model carries last year&apos;s ratings forward while league scoring keeps rising.</li>
        <li>Small samples are noisy: a few weeks of results tell you very little. The backtest on the Model page is the better guide.</li>
      </ul>

      <SectionTitle>Data</SectionTitle>
      <p>
        Box scores, schedules and closing lines come from the{" "}
        <a className={link} href="https://github.com/sportsdataverse/hoopR-nba-data" target="_blank" rel="noreferrer">
          hoopR NBA data
        </a>{" "}
        by the SportsDataverse project, licensed{" "}
        <a className={link} href="https://creativecommons.org/licenses/by/4.0/" target="_blank" rel="noreferrer">
          CC BY 4.0
        </a>
        . We changed it: we turned the box scores into ratings, rest and availability features, and the closing lines are used only to grade the model.
        Live scores, sportsbook lines, rosters and the injury report come from ESPN&apos;s public feeds. Team names belong to their owners and are used
        for identification only. The code is open at{" "}
        <a className={link} href={REPO_URL} target="_blank" rel="noreferrer">
          the project repository
        </a>
        .
      </p>

      <SectionTitle>Disclaimer</SectionTitle>
      <p>
        {SITE_NAME} is an independent project. It is not affiliated with the NBA, ESPN or any sportsbook. Everything here is for analysis and
        entertainment and is not betting advice. Past results don&apos;t predict future ones.
      </p>
    </div>
  );
}
