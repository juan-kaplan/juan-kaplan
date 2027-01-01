# Juan Kaplan

<p align="center">
<picture>
  <source media="(prefers-reduced-motion: reduce)" srcset="https://raw.githubusercontent.com/juan-kaplan/juan-kaplan/output/room.png">
  <img src="https://raw.githubusercontent.com/juan-kaplan/juan-kaplan/output/room.webp" width="100%" alt="Juan Kaplan's room in isometric view: a desk with two monitors, one spelling his name, a four-legged robot walking, three small drones flying through a hoop, a mecanum-wheeled robot, and a window showing the current weather in Buenos Aires.">
</picture>
</p>

I build robots and machine learning systems. I am based in Buenos Aires, at Universidad de San Andrés, where I co-founded [AIR Club UdeSA](https://github.com/AIRclub-UdeSA), the robotics and AI club.

## Robots

<p align="center">
  <a href="https://github.com/AIRclub-UdeSA/yahboom_rosmaster">
    <img src="https://raw.githubusercontent.com/AIRclub-UdeSA/yahboom_rosmaster/main/docs/media/donatello-simulator.gif" width="100%" alt="Donatello, a mecanum robot, driving in Gazebo next to its sensor view in RViz">
  </a>
</p>

**[yahboom_rosmaster](https://github.com/AIRclub-UdeSA/yahboom_rosmaster)**: Donatello, the AIR Club's mecanum robot, simulated in ROS 2 and Gazebo with LiDAR, IMU and a depth camera. Its real-hardware side lives in [physical_rosmaster](https://github.com/AIRclub-UdeSA/physical_rosmaster).

- **[krazy8](https://github.com/juan-kaplan/krazy8)**: one to three Crazyflie drones flying in formation through a window in a virtual wall, in simulation and in the lab. A safety node lands everything if a rule is broken.
- **[go2-toolkit](https://github.com/juan-kaplan/go2-toolkit)**: drive a Unitree Go2 quadruped from Python at the joint level, with the same code in MuJoCo and on the robot. It grew out of a thesis project on gait control.
- **[marauder](https://github.com/juan-kaplan/marauder)**: odometry, ICP scan matching, mapping and Teach-and-Repeat navigation in ROS 2, built with teammates for a mobile robotics course. *Leaves a trail, walks it back.*

## Research

**[Active Learners as Efficient PRP Rerankers](https://aclanthology.org/2026.findings-emnlp.1216/)**<br>
J. Figueiredo Paschmann, **J. Kaplan**, F. Nattero, S. M. Barron Bucolo, J. Wisznia, L. Del Corro. *Findings of EMNLP 2026.*<br>
[Paper](https://aclanthology.org/2026.findings-emnlp.1216/) | [arXiv](https://arxiv.org/abs/2605.14236) | [Code](https://github.com/jerecoder/IReranker)

<details>
<summary>What it is about, in plain words</summary>
<br>

An LLM can rerank search results by comparing two documents at a time, but each comparison costs a model call. We treat this as active learning from noisy comparisons: choose which pair to ask about next, so the ranking gets better with fewer calls. We also ask each pair in a random order, using one call instead of two, so that the model's position bias averages out as noise.

</details>

## Also

- [airclub-site](https://github.com/AIRclub-UdeSA/airclub-site) and [jar_site](https://github.com/AIRclub-UdeSA/jar_site): the websites behind the club and its events.
- [AI_Image_Detector](https://github.com/juan-kaplan/AI_Image_Detector): telling real photos from AI-generated ones.
- [la-razzia](https://github.com/juan-kaplan/la-razzia): an 8-bit Buenos Aires arcade game, built for fun.

[LinkedIn](https://www.linkedin.com/in/juan-kaplan/) | [Google Scholar](https://scholar.google.com/citations?user=8SrXkl4AAAAJ&hl=en)
