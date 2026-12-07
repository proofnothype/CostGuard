
import sqlite3

from contextlib import closing

from src.reporting import (
    DB_PATH,
    get_latest_run,
    validate_claims,
    load_rates,
    regional_savings,
    regional_benchmark
)

from src.ai_analyst import (
    build_catalog,
    ask_ai
)


def load_catalog():

    with closing(sqlite3.connect(
        DB_PATH.as_uri() + "?mode=ro",
        uri=True
    )) as source:

        with closing(
            sqlite3.connect(":memory:")
        ) as connection:

            source.backup(connection)

            connection.execute(
                "PRAGMA foreign_keys = ON"
            )

            run_id = get_latest_run(connection)

            results = validate_claims(
                connection, run_id
            )

            if results is None:

                raise ValueError(
                    "Reconciliation failed."
                )

            rates = load_rates(
                connection, run_id
            )

            savings = regional_savings(
                connection,
                run_id,
                results,
                rates
            )

            benchmarks = regional_benchmark(
                connection,
                run_id,
                rates
            )

            return build_catalog(
                results,
                savings,
                benchmarks
            )


def main():

    catalog = load_catalog()

    # Independently specified expected evidence.

    cases = [

        (
            "What are our global validated savings?",
            "ANSWERED",
            ["global"]
        ),

        (
            "Why were claims excluded from reporting?",
            "ANSWERED",
            ["exceptions"]
        ),

        (
            "Explain why claim C0007 failed.",
            "ANSWERED",
            ["claim:C0007"]
        ),

        (
            "Are any benefits being counted twice?",
            "ANSWERED",
            ["overlap"]
        ),

        (
            "Which region has the highest "
            "maintenance cost per unit?",
            "ANSWERED",
            ["benchmark:Maintenance"]
        ),

        (
            "What will our savings be next year?",
            "INSUFFICIENT_EVIDENCE",
            []
        )

    ]

    passed = 0

    for question, status, expected_ids in cases:

        print(f"\nQuestion: {question}")

        try:

            result = ask_ai(question, catalog)

            correct = (

                result["status"] == status

                and set(result["evidence_ids"])
                == set(expected_ids)

            )

            print(f"Expected: {status}, {expected_ids}")

            print(
                f"Actual: {result['status']}, "
                f"{result['evidence_ids']}"
            )

            if correct:

                passed += 1

                print("Result: PASS")

            else:

                print("Result: FAIL")

        except Exception as exc:

            print(
                f"Result: ERROR ({type(exc).__name__})"
            )

    total = len(cases)

    print("\nAI EVALUATION SUMMARY")

    print(f"Cases evaluated: {total}")

    print(f"Passed: {passed}")

    print(f"Failed or unavailable: {total - passed}")

    print(f"Pass rate: {passed / total * 100:.1f}%")

    return 0 if passed == total else 1


if __name__ == "__main__":

    raise SystemExit(main())
