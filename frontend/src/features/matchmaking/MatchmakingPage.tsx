import { useState } from "react";
import { useSocket } from "../../socket";
import { Button } from "../../components/ui/Button";
import { Input } from "../../components/ui/Input";
import { Select } from "../../components/ui/Select";
import "./MatchmakingPage.css";

export default function MatchmakingPage() {
  const { status: socketStatus, isConnected } = useSocket();
  const [role, setRole] = useState("random");
  const [minAge, setMinAge] = useState("18");
  const [maxAge, setMaxAge] = useState("35");
  const [gender, setGender] = useState("any");

  const validAges =
    minAge !== "" &&
    maxAge !== "" &&
    Number.isInteger(Number(minAge)) &&
    Number.isInteger(Number(maxAge)) &&
    Number(minAge) >= 18 &&
    Number(maxAge) <= 100 &&
    Number(minAge) <= Number(maxAge);

  return (
    <main className="matchmaking-page">
      <section className="matchmaking-card">
        <h1>Find Your Language Partner 🌍</h1>
        <p>
          Choose your preferences and find someone
          to practice with!
        </p>

        <p className="matchmaking-connection" role="status">

          WebSocket: {socketStatus}
          {isConnected ? " 🟢" : " ⚪"}
        </p>

        <Select
          id="role"
          label="Preferred role"
          value={role}
          onChange={(e) => setRole(e.target.value)}
          options={[
            { value: "random", label: "Random" },
            { value: "learner", label: "Learner" },
            { value: "teacher", label: "Teacher" },
          ]}
        />

        <div className="matchmaking-ages">
          <Input
            id="minAge"
            label="Minimum age"
            type="number"
            min="18"
            max="100"
            value={minAge}
            onChange={(e) => setMinAge(e.target.value)}
          />

          <Input
            id="maxAge"
            label="Maximum age"
            type="number"
            min="18"
            max="100"
            value={maxAge}
            onChange={(e) => setMaxAge(e.target.value)}
          />
        </div>

        <Select
          id="gender"
          label="Gender preference"
          value={gender}
          onChange={(e) => setGender(e.target.value)}
          options={[
            { value: "any", label: "Any" },
            { value: "female", label: "Female" },
            { value: "male", label: "Male" },
          ]}
        />

        <div className="matchmaking-actions">
          <Button disabled>Find Partner</Button>
          {!validAges && (
            <p role="alert">
              Enter ages between 18 and 100,
              with minimum not above maximum.
            </p>
          )}
        </div>

        <p className="matchmaking-note">
          Matchmaking queue integration is pending BE-06.
        </p>
      </section>
    </main>
  );
}
