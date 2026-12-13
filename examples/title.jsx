import React from 'react';
import {AbsoluteFill, Composition, interpolate, registerRoot, useCurrentFrame} from 'remotion';

const Title = () => {
  const frame = useCurrentFrame();
  const width = interpolate(frame, [0, 36], [0, 460], {extrapolateRight: 'clamp'});
  return <AbsoluteFill style={{backgroundColor: '#101c30', color: '#e4f7ff',
    fontFamily: 'sans-serif', justifyContent: 'center', paddingLeft: 80}}>
    <div style={{fontSize: 16, letterSpacing: 5, color: '#67eac8'}}>02 / EDIT</div>
    <strong style={{fontSize: 72}}>IN MOTION</strong>
    <div style={{height: 5, width, backgroundColor: '#67eac8'}} />
  </AbsoluteFill>;
};

const Root = () => <Composition id="Title" component={Title}
  durationInFrames={48} fps={24} width={640} height={360} />;
registerRoot(Root);
