"""Train the Battleship PPO agent."""

import argparse

from sb3_contrib import MaskablePPO
from stable_baselines3.common.callbacks import CheckpointCallback
from stable_baselines3.common.env_checker import check_env

from rl_env import BattleshipEnv


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--timesteps", type=int, default=2_000_000)
    parser.add_argument("--resume", default=None)
    args = parser.parse_args()

    env = BattleshipEnv()
    check_env(env, warn=True)

    checkpoint_callback = CheckpointCallback(
        save_freq=250_000,
        save_path="./checkpoints/",
        name_prefix="battleship",
    )

    if args.resume:
        model = MaskablePPO.load(args.resume, env=env, device="auto")
        reset_num_timesteps = False
    else:
        model = MaskablePPO(
            "MlpPolicy",
            env,
            verbose=1,
            device="auto",
            learning_rate=1e-4,
            n_steps=4096,
            batch_size=512,
            gamma=0.995,
            ent_coef=0.01,
            policy_kwargs={"net_arch": [256, 256]},
            tensorboard_log="./tensorboard/",
        )
        reset_num_timesteps = True

    model.learn(
        total_timesteps=args.timesteps,
        callback=checkpoint_callback,
        reset_num_timesteps=reset_num_timesteps,
    )

    model.save("battleship_ppo")
    env.close()
    print("Saved trained model as battleship_ppo.zip")


if __name__ == "__main__":
    main()
