# Abstract

Deep learning based depth estimation has been widely used in autonomous driving. However, the existing method is consist of heavy backbones which is difficult to deploy on embedded device. In this paper, we propose a lightweight student network distilled from Metric3D, and we proves that the proposed method significantly improve the accuracy from 85.3% to 91.2% [12] on KITTI (see Fig. 3). The results demonstrate that lidar-based pseudo point cloud may be generated from monocular images, and the student model run at 32 ms per frame on Jetson Orin. Compared with the teacher model, our method achieve 1.4x speedup with only 0.8% drop in Abs Rel.

# 1 Introduction

Monocular depth estimation is a fundamental task for 3D perception. Recent works [3], [4] show that vision transformers can improve the accuracy, but they need large memory. To address this issue, we distill Metric3D into a small network. The pseudo point cloud generated from the depth map is shown in Figure 2.

| Split | Frames | Notes |
|---|---|---|
| train | 37,125 | official |
| val | 4,424 | official |
