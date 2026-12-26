import torch
import torch.nn as nn
import torch.nn.functional as F

class AttentionPooling(nn.Module):
    def __init__(self, hidden_dim):
        super().__init__()
        self.attn=nn.Sequential(nn.Linear(hidden_dim,hidden_dim//2),nn.Tanh(),nn.Linear(hidden_dim//2,1))
    def forward(self,x):
        weights=F.softmax(self.attn(x).squeeze(-1),dim=1)
        return torch.bmm(weights.unsqueeze(1),x).squeeze(1),weights

class SentinelNIDS(nn.Module):
    # Architecture follows Appendix 2 of the SENTINEL report.
    def __init__(self,num_features,num_classes=5,dropout=.3):
        super().__init__()
        self.conv_block=nn.Sequential(
          nn.Conv1d(1,64,3,padding=1),nn.BatchNorm1d(64),nn.ReLU(inplace=True),nn.Dropout(dropout*.5),
          nn.Conv1d(64,128,3,padding=1),nn.BatchNorm1d(128),nn.ReLU(inplace=True),nn.Dropout(dropout*.5))
        self.bilstm=nn.LSTM(128,128,num_layers=2,batch_first=True,bidirectional=True,dropout=dropout)
        self.attention=AttentionPooling(256)
        self.classifier=nn.Sequential(nn.Linear(256,128),nn.BatchNorm1d(128),nn.ReLU(inplace=True),nn.Dropout(dropout),nn.Linear(128,num_classes))
    def forward(self,x):
        x=self.conv_block(x.unsqueeze(1)).permute(0,2,1)
        x,_=self.bilstm(x);x,_=self.attention(x)
        return self.classifier(x)
